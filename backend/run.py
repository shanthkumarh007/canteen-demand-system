"""Start the development server:  python run.py   (http://127.0.0.1:5001; 5000 is taken by AirPlay on macOS)"""
import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5001")), debug=os.getenv("FLASK_DEBUG") == "1")
