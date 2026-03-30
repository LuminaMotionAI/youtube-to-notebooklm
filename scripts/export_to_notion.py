import os
import sys
import json
import subprocess
import argparse
from datetime import datetime
from notion_client import Client

# Configuration — set these as environment variables (see .env.example)
NOTION_API_KEY = os.environ.get("NOTION_API_KEY")
NOTION_DATABASE_ID = os.environ.get("NOTION_DATABASE_ID")

if not NOTION_API_KEY or not NOTION_DATABASE_ID:
    print("❌ Error: NOTION_API_KEY and NOTION_DATABASE_ID environment variables must be set.")
    print("   Copy .env.example to .env.local and fill in your values.")
    sys.exit(1)

def get_notebook_data(notebook_id):
    """Retrieves notebook title and source URL."""
    title = "Untitled Notebook"
    source_url = None
    
    try:
        # Get notebook title
        result = subprocess.run(
            ["nlm", "notebook", "list", "--json"],
            capture_output=True,
            text=True,
            check=True
        )
        output = result.stdout
        start_idx = output.find('[')
        end_idx = output.rfind(']')
        if start_idx != -1 and end_idx != -1:
            data = json.loads(output[start_idx:end_idx+1])
        else:
            data = []
            
        notebooks = data.get("notebooks", []) if isinstance(data, dict) else data
        for nb in notebooks:
            if nb.get("id") == notebook_id:
                title = nb.get("title")
                break
                
        # Try to get Source URL from 'source list'
        try:
            source_result = subprocess.run(
                ["nlm", "source", "list", notebook_id, "--json"],
                capture_output=True,
                text=True
            )
            if source_result.returncode == 0:
                output = source_result.stdout
                start_idx = output.find('[')
                end_idx = output.rfind(']')
                if start_idx != -1 and end_idx != -1:
                    sources = json.loads(output[start_idx:end_idx+1])
                    if sources and len(sources) > 0:
                         source_url = sources[0].get("url")
        except:
             pass

        # Fallback: Regex search in 'notebook get' output for YouTube URL
        if not source_url:
             import re
             try:
                get_res = subprocess.run(["nlm", "notebook", "get", notebook_id, "--json"], capture_output=True, text=True)
                if get_res.returncode == 0:
                     # Find https://youtu.be/... or https://www.youtube.com/...
                     match = re.search(r'(https?://(youtu\.be/|www\.youtube\.com/watch\?v=)[\w-]+)', get_res.stdout)
                     if match:
                         source_url = match.group(1)
             except Exception as e:
                 print(f"Fallback URL search failed: {e}")

    except Exception as e:
        print(f"Error getting notebook metadata: {e}")

    return title, source_url

def get_notebook_summary(notebook_id):
    """Retrieves AI-generated summary."""
    try:
        result = subprocess.run(
            ["nlm", "notebook", "describe", notebook_id, "--json"],
            capture_output=True,
            text=True,
            check=True
        )
        output = result.stdout.strip()
        
        # Format can sometimes include CLI warning messages at the end
        import json
        start_idx = output.find('{')
        end_idx = output.rfind('}')
        if start_idx != -1 and end_idx != -1:
            json_str = output[start_idx:end_idx+1]
            try:
                data = json.loads(json_str)
                if "value" in data and "summary" in data["value"]:
                    return " ".join(data["value"]["summary"]).strip()
            except json.JSONDecodeError:
                pass
                
        return ""
    except subprocess.CalledProcessError as e:
        print(f"Error getting notebook summary: {e}")
        return ""

def get_artifact_links(notebook_id):
    """Retrieves links for Audio, Video, and Slides."""
    audio_url = None
    video_url = None
    slides_url = None

    try:
        script = """
import sys, json
from notebooklm_tools.core.client import NotebookLMClient
from notebooklm_tools.core.auth import load_cached_tokens

try:
    cached = load_cached_tokens()
    if not cached:
        print("[]")
        sys.exit(0)
        
    client = NotebookLMClient(
        cookies=cached.cookies,
        csrf_token=cached.csrf_token,
        session_id=cached.session_id
    )
    artifacts = client.poll_studio_status(sys.argv[1])
    print(json.dumps(artifacts))
except Exception as e:
    print("[]")
"""
        result = subprocess.run(
            ["uv", "tool", "run", "--with", "notebooklm-mcp-cli", "python3", "-c", script, notebook_id],
            capture_output=True,
            text=True
        )
        output = result.stdout
        start_idx = output.find('[')
        end_idx = output.rfind(']')
        if start_idx != -1 and end_idx != -1:
            status_data = json.loads(output[start_idx:end_idx+1])
        elif output.strip():
            # In case the list is empty or something weird
            try:
                status_data = json.loads(output)
            except:
                status_data = []
        else:
            status_data = []
        
        for artifact in status_data:
            if artifact.get("type") == "audio" and artifact.get("status") == "completed":
                audio_url = artifact.get("audio_url") or artifact.get("url")
            elif artifact.get("type") == "video" and artifact.get("status") == "completed":
                video_url = artifact.get("video_url") or artifact.get("url")
            elif artifact.get("type") == "slide_deck" and artifact.get("status") == "completed":
                slides_url = artifact.get("slide_deck_url") or artifact.get("url")
        
        return audio_url, video_url, slides_url

    except subprocess.CalledProcessError as e:
        print(f"Error getting artifact status: {e}")
        return None, None, None
    except json.JSONDecodeError as e:
        print(f"Error parsing artifact status: {e}")
        return None, None, None

def create_notion_page(notebook_id, title, summary, source_url, audio_url, video_url, slides_url):
    """Creates or updates a page in Notion."""
    notion = Client(auth=NOTION_API_KEY)
    
    # Use current time for the 'Date' property to allow Calendar view (with local timezone)
    current_date = datetime.now().astimezone().isoformat()

    notebook_url = f"https://notebooklm.google.com/notebook/{notebook_id}"

    properties = {
        "이름": {
            "title": [{"text": {"content": title}}]
        },
        "유튜브 URL": {
            "url": source_url
        },
        "AI 모델 URL": {
            "url": notebook_url
        },
        "Audio (URL)": {
            "url": audio_url
        },
        "Video (URL)": {
            "url": video_url
        },
        "Slides (URL)": {
            "url": slides_url
        },
        "날짜": {
            "date": {"start": current_date}
        }
    }

    try:
        # Check if page already exists for this notebook
        # Using search instead of query to support older notion-client versions seamlessly
        # Sort by last edited time to find recent duplicates easily, bypassing search index lag
        response = notion.search(
            sort={"direction": "descending", "timestamp": "last_edited_time"},
            filter={"value": "page", "property": "object"},
            page_size=50
        )
        
        # Filter for the exact Notebook URL and the correct database
        existing_pages = []
        for p in response.get("results", []):
            try:
                # Check if it belongs to this database
                parent_id = p.get("parent", {}).get("database_id", "").replace("-", "")
                target_id = NOTION_DATABASE_ID.replace("-", "")
                if parent_id == target_id:
                    props = p.get("properties", {})
                    if "AI 모델 URL" in props:
                        if props["AI 모델 URL"].get("url") == notebook_url:
                            existing_pages.append(p)
            except Exception:
                pass

    except Exception as e:
        print(f"Warning: Failed to query Notion DB: {e}")
        existing_pages = []

    if existing_pages:
        page_id = existing_pages[0]["id"]
        try:
            notion.pages.update(
                page_id=page_id,
                properties=properties
            )
            print(f"✅ Successfully updated existing Notion page for: {title}")
        except Exception as e:
            print(f"❌ Error updating Notion page: {e}")
    else:
        children = [
            {
                "object": "block",
                "type": "heading_2",
                "heading_2": {
                    "rich_text": [{"text": {"content": "AI Summary"}}]
                }
            },
            {
                "object": "block",
                "type": "paragraph",
                "paragraph": {
                    "rich_text": [{"text": {"content": summary[:2000] if summary else "No summary available."}}] # Notion block limit
                }
            }
        ]

        try:
            notion.pages.create(
                parent={"database_id": NOTION_DATABASE_ID},
                properties=properties,
                children=children
            )
            print(f"✅ Successfully created Notion page for: {title}")
        except Exception as e:
            print(f"❌ Error creating Notion page: {e}")

def main():
    parser = argparse.ArgumentParser(description="Export NotebookLM data to Notion.")
    parser.add_argument("notebook_id", help="The ID of the notebook to export.")
    parser.add_argument("youtube_url", nargs="?", help="The original YouTube URL.")
    parser.add_argument("--youtube", help="Manual YouTube URL override")
    parser.add_argument("--audio", help="Manual Audio URL override")
    parser.add_argument("--video", help="Manual Video URL override")
    parser.add_argument("--slides", help="Manual Slides URL override")
    
    args = parser.parse_args()
    notebook_id = args.notebook_id
    
    # Extract UUID if the user passed a full URL from browser
    import re
    match = re.search(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', notebook_id)
    if match:
        notebook_id = match.group(0)

    youtube_url = args.youtube_url
    
    if args.youtube:
        youtube_url = args.youtube
        
    print(f"Processing notebook: {notebook_id}...")
    
    title, fetched_source_url = get_notebook_data(notebook_id)
    source_url = youtube_url or fetched_source_url
    if not title:
        print("Failed to get notebook data.")
        sys.exit(1)
        
    print(f"Title: {title}")
    print(f"Source: {source_url}")

    print("Fetching summary...")
    summary = get_notebook_summary(notebook_id)
    
    print("Fetching artifact links...")
    audio, video, slides = get_artifact_links(notebook_id)
    
    # Override if provided via CLI
    if args.audio:
        audio = args.audio
    if args.video:
        video = args.video
    if args.slides:
        slides = args.slides
    
    print(f"Audio: {audio}")
    print(f"Video: {video}")
    print(f"Slides: {slides}")

    print("Exporting to Notion...")
    try:
        create_notion_page(notebook_id, title, summary, source_url, audio, video, slides)
    except Exception as e:
        print(f"Failed to export to Notion: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
