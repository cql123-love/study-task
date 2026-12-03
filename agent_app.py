"""Experiment 3 entry point; original app.py remains Experiment 1."""
import os

from studyagent.web import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5093")), debug=False)
