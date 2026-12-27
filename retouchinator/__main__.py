import sys, os
def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--ai-worker":
        from retouchinator.core.ai import worker_main; return worker_main(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 0)
    if "--version" in sys.argv: from retouchinator import APP, VERSION; print(APP, VERSION); return
    if "--selftest" in sys.argv: from retouchinator.selftest import run; sys.exit(run())
    if "--stapel" in sys.argv or "--batch" in sys.argv: from retouchinator.cli import main as m; sys.exit(m([a for a in sys.argv[1:] if a not in ("--stapel", "--batch")]))
    from retouchinator.ui.main import run; sys.exit(run(sys.argv))
if __name__ == "__main__": main()
