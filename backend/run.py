
import os
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

from app import create_app

# Create Flask application
app = create_app()

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
