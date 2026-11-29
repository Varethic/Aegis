import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "src.main:app",
        host=os.getenv("Host", "0.0.0.0"),
        port=int(os.getenv("Port", "8000")),
    )