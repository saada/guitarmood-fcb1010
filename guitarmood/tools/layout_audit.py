"""GuitarMood's layout audit (D93): every panel at every window size, linted from the live QML item tree.

  uv run --project guitarmood guitarmood/tools/layout_audit.py [PANEL ...] [--quick] [--sizes WxH,...]

The work is in guitarmood/src/guitarmood/audit/ (probe.py inside the app, lint.py the rules, run.py this
CLI, fixtures.py the data); `--help` lists the options. Display only: it never starts or stops the rig.
"""

from guitarmood.audit.run import main

if __name__ == "__main__":
    main()
