import os, sys
sys.dont_write_bytecode = True; sys.frozen = True
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.environ.setdefault("RETOUCHINATOR_MODELS", os.path.join(R, "models"))
if sys.stderr is None: sys.stderr = open(os.devnull, "w")
if sys.stdout is None: sys.stdout = open(os.devnull, "w")
else:
    try: sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass
from retouchinator.__main__ import main
main()
