"""Runs app/streamlit_app.py against a stand-in 'streamlit' module.

This catches logic errors, NameErrors and wrong calls into our own modules. It cannot catch
differences in the real Streamlit API, so the real app should still be opened once by hand.
"""
import importlib.util
import os
import sys
import types
import unittest

from tests.review_helpers import ROOT, make_workspace
from payroll_validator import dashboard_data as dd


class Fake:
    """Context manager / namespace that records calls and answers widgets with defaults."""
    def __init__(self, state):
        self.s = state

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        s = self.s

        def call(*args, **kw):
            s["calls"].append(name)
            if name == "columns":
                n = args[0] if isinstance(args[0], int) else len(args[0])
                return [Fake(s) for _ in range(n)]
            if name == "tabs":
                return [Fake(s) for _ in args[0]]
            if name == "selectbox":
                opts = list(args[1])
                s["selectboxes"].append((args[0], opts))
                return opts[kw.get("index", 0)] if opts else None
            if name == "text_input":
                return s["inputs"].get(kw.get("key") or args[0], "")
            if name == "text_area":
                return s["note"]
            if name == "form_submit_button":
                return s["submit"]
            if name == "button":
                return False
            if name == "download_button":
                s["downloads"].append((args[0], args[1]))
                return False
            if name == "form":
                return Fake(s)
            if name == "error":
                s["errors"].append(args[0])
            if name == "success":
                s["successes"].append(args[0])
            return Fake(s)
        return call


def load_app(state):
    st = Fake(state)
    st.sidebar = Fake(state)
    st.rerun = lambda: state["calls"].append("rerun")
    mod = types.ModuleType("streamlit")
    mod.__getattr__ = lambda name: getattr(st, name)
    sys.modules["streamlit"] = mod
    spec = importlib.util.spec_from_file_location("streamlit_app", os.path.join(ROOT, "app", "streamlit_app.py"))
    app = importlib.util.module_from_spec(spec)
    os.environ["PAYROLL_REVIEW_DB"] = state["db"]
    os.environ["PAYROLL_RUNS_DIR"] = state["runs"]
    spec.loader.exec_module(app)        # module ends with main(), which draws the page
    return app


class AppSmoke(unittest.TestCase):
    def tearDown(self):
        sys.modules.pop("streamlit", None)

    def state(self, w, **kw):
        s = {"calls": [], "selectboxes": [], "inputs": {}, "note": "", "submit": False,
             "downloads": [], "errors": [], "successes": [], "db": w["db"], "runs": w["runs"]}
        s.update(kw)
        return s

    def test_page_draws_everything_without_error(self):
        w = make_workspace(); w["conn"].close()
        s = self.state(w)
        load_app(s)
        self.assertEqual(len(s["downloads"]), 3)
        self.assertIn("dataframe", s["calls"])
        self.assertIn("tabs", s["calls"])

    def test_empty_database_shows_start_message(self):
        w = make_workspace(); w["conn"].close()
        import shutil
        shutil.rmtree(w["runs"]); os.remove(w["db"])
        s = self.state(w)
        load_app(s)
        self.assertIn("info", s["calls"])

    def test_save_decision_without_name_shows_error_and_saves_nothing(self):
        w = make_workspace(); w["conn"].close()
        s = self.state(w, submit=True)
        load_app(s)
        self.assertTrue(s["errors"])
        from payroll_validator import review_store as rs
        c = rs.connect(w["db"])
        self.assertEqual(c.execute("SELECT COUNT(*) FROM review_events").fetchone()[0], 0)

    def test_save_decision_with_name_persists(self):
        w = make_workspace(); w["conn"].close()
        s = self.state(w, submit=True, inputs={"reviewer": "Minh"})
        # selectbox default index is the finding's current status (Open), so decision = Open + name
        load_app(s)
        self.assertFalse(s["errors"])
        self.assertIn("rerun", s["calls"])
        from payroll_validator import review_store as rs
        c = rs.connect(w["db"])
        row = c.execute("SELECT reviewer, status FROM review_events").fetchone()
        self.assertEqual((row[0], row[1]), ("Minh", "Open"))


if __name__ == "__main__":
    unittest.main()


class NoStreamlitMagic(unittest.TestCase):
    """Streamlit prints any bare expression statement that is not a plain call, so forbid them."""
    def test_no_bare_non_call_expression_statements(self):
        import ast
        src = open(os.path.join(ROOT, "app", "streamlit_app.py")).read()
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, ast.Expr):
                ok = isinstance(node.value, (ast.Call, ast.Constant))
                self.assertTrue(ok, f"line {node.lineno}: bare expression would be printed by Streamlit")
