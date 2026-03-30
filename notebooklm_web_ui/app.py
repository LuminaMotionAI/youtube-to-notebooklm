import os
import subprocess
from flask import Flask, render_template, request, Response

app = Flask(__name__)

# Base directory where scripts live
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_PATH = os.path.join(BASE_DIR, "scripts", "process_video.sh")

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/process", methods=["POST"])
def process():
    data = request.get_json()
    youtube_url = data.get("youtube_url")
    notebook_title = data.get("notebook_title", "")

    if not youtube_url:
        return {"error": "YouTube URL is required"}, 400

    def generate_log():
        # Yield initial message
        yield f"data: 🚀 Starting process for {youtube_url}\\n\\n"
        
        args = [SCRIPT_PATH, youtube_url]
        if notebook_title:
            args.append(notebook_title)

        process = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            cwd=BASE_DIR
        )

        for line in iter(process.stdout.readline, ''):
            # Send each line as SSE (Server-Sent Events)
            # Replace single quotes or newlines if needed, but for SSE, each line must start with "data: "
            yield f"data: {line}\\n\\n"

        process.stdout.close()
        return_code = process.wait()
        
        if return_code == 0:
            yield "data: [PROCESS_COMPLETED]\\n\\n"
        else:
            yield f"data: ❌ Process failed with exit code {return_code}\\n\\n"

    return Response(generate_log(), mimetype="text/event-stream")

if __name__ == "__main__":
    print("🚀 Starting local server at http://127.0.0.1:5001")
    app.run(host="127.0.0.1", port=5001, debug=True)
