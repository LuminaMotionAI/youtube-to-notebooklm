#!/bin/bash

# Default values
TIMEOUT_SECONDS=600 # 10 minutes timeout for artifacts
POLL_INTERVAL=30

function print_usage() {
    echo "Usage: $0 <YOUTUBE_URL> [NOTEBOOK_TITLE]"
    echo "Example: $0 https://youtu.be/example 'My Video Analysis'"
}

if [ -z "$1" ]; then
    print_usage
    exit 1
fi

YOUTUBE_URL="$1"
TITLE="${2:-YouTube Analysis $(date +%Y-%m-%d)}"

echo "🚀 Starting Workflow for: $YOUTUBE_URL"

# 1. Create Notebook
echo "📦 Creating Notebook..."
# We use a temporary file to capture output because pipe buffering can be tricky with some tools
OUT_FILE=$(mktemp)
nlm notebook create "$TITLE" > "$OUT_FILE"
# Try to grep the ID. The output format is usually "Created notebook: ... \n ID: <UUID>"
NOTEBOOK_ID=$(grep -oE '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}' "$OUT_FILE" | head -n 1)
rm "$OUT_FILE"

if [ -z "$NOTEBOOK_ID" ]; then
    echo "❌ Failed to create notebook. Please check your nlm configuration."
    exit 1
fi

echo "✅ Notebook Created: $TITLE (ID: $NOTEBOOK_ID)"

# 2. Add Source
echo "🔗 Adding Source (This may take a moment)..."
nlm source add "$NOTEBOOK_ID" --url "$YOUTUBE_URL" --wait > /dev/null

# 3. Rename Notebook using Python to parse JSON safely
echo "📝 Updating Notebook Title..."
REAL_TITLE=$(nlm source list "$NOTEBOOK_ID" --json | python3 -c "import sys, json; data=json.load(sys.stdin); print(data[0]['title'] if data else '')" 2>/dev/null)

if [ ! -z "$REAL_TITLE" ]; then
    echo "   New Title: $REAL_TITLE"
    nlm notebook rename "$NOTEBOOK_ID" "$REAL_TITLE" > /dev/null
else
    echo "   Could not fetch title, keeping default."
fi

# 4. Generate Artifacts
echo "🎙️ Triggering Artifact Generation..."
# We run these in background to start them in parallel
nlm audio create "$NOTEBOOK_ID" --format deep_dive --language ko --confirm > /dev/null &
nlm video create "$NOTEBOOK_ID" --format explainer --language ko --confirm > /dev/null &
nlm slides create "$NOTEBOOK_ID" --format detailed_deck --language ko --confirm > /dev/null &

echo "⏳ Waiting for Artifact generation tasks to be submitted..."
wait

echo "⏳ Waiting for Artifacts to complete (Timeout: ${TIMEOUT_SECONDS}s)..."

START_TIME=$(date +%s)
while true; do
    CURRENT_TIME=$(date +%s)
    ELAPSED=$((CURRENT_TIME - START_TIME))
    
    if [ "$ELAPSED" -gt "$TIMEOUT_SECONDS" ]; then
        echo "⚠️ Timeout reached. Proceeding with available artifacts..."
        break
    fi

    # Check status using Python to parse check for "in_progress" or "unknown" (which usually means queued/starting)
    # We allow "completed" or "failed". We wait if ANY are "in_progress" or "unknown".
    # Actually "unknown" can sometimes be persistent if generation failed silently, so strictly checking "in_progress" might be safer?
    # But usually it goes unknown -> in_progress -> completed.
    STATUS_JSON=$(nlm studio status "$NOTEBOOK_ID" --json 2>/dev/null)
    
    # Wait for all 3 requested artifacts (audio, video, slides) to complete or fail.
    # We print the number of pending artifacts. If parsing fails or <3 artifacts exist, we wait.
    PENDING_COUNT=$(echo "$STATUS_JSON" | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    if not isinstance(data, list):
        print(3)
    else:
        done = sum(1 for x in data if x.get('status') in ['completed', 'failed'])
        print(max(0, 3 - done))
except Exception:
    print(3)
" 2>/dev/null)

    if [ "$PENDING_COUNT" -eq "0" ]; then
        echo "✅ Artifact generation finished!"
        break
    fi
    
    echo "   ... Still processing ($PENDING_COUNT items pending). ${ELAPSED}s elapsed."
    sleep "$POLL_INTERVAL"
done

# 5. Export to Notion
echo "📤 Exporting to Notion..."
# Note: We pass the YouTube URL explicitly to save a brittle API fetch
python3 scripts/export_to_notion.py "$NOTEBOOK_ID" "$YOUTUBE_URL"

echo "🎉 Workflow Complete!"
echo "   Notebook ID: $NOTEBOOK_ID"
echo "   You can view it at: https://notebooklm.google.com/notebook/$NOTEBOOK_ID"
