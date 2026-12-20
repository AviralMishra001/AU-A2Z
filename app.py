cat > app.py <<'E'
import uvicorn
from au.api import app

uvicorn.run(app, host="0.0.0.0", port=7860)
E
