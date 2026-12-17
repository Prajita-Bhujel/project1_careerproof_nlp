"""Run the app: ``python -m careerproof`` (serves the API and, if built, the frontend)."""

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Run CareerProof NP")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true", help="Restart on code changes (development)")
    args = parser.parse_args()
    uvicorn.run("careerproof.main:app", host=args.host, port=args.port, reload=args.reload, access_log=False)


if __name__ == "__main__":
    main()
