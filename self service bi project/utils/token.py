# token_manager.py
import streamlit as st

class Token_Manager:
    def __init__(self, max_tokens=5000):
        """
        TokenManager tracks token usage for input prompts and SQL/model outputs.
        max_tokens: Maximum allowed tokens per session.
        """
        if 'token_state' not in st.session_state:
            st.session_state.token_state = {
                "input": 0,
                "output": 0,
                "total": 0,
                "max": max_tokens
            }

    def add_input(self, count: int):
        """Add tokens from user input (e.g., question length)."""
        st.session_state.token_state["input"] += count
        st.session_state.token_state["total"] += count
        self._check_limit()

    def add_output(self, count: int):
        """Add tokens from model output (e.g., SQL/result length)."""
        st.session_state.token_state["output"] += count
        st.session_state.token_state["total"] += count
        self._check_limit()

    def _check_limit(self):
        """Warn if total tokens exceed the maximum allowed."""
        if st.session_state.token_state["total"] > st.session_state.token_state["max"]:
            st.warning("⚠️ Maximum token limit reached! Consider resetting the session.")

    def get_usage(self):
        """Return current token usage with remaining tokens."""
        state = st.session_state.token_state
        remaining = max(0, state["max"] - state["total"])
        return {
            "input": state["input"],
            "output": state["output"],
            "total": state["total"],
            "remaining": remaining
        }

    def reset_tokens(self):
        """Reset all token counters for a new session or refresh."""
        st.session_state.token_state["input"] = 0
        st.session_state.token_state["output"] = 0
        st.session_state.token_state["total"] = 0
        st.success("✅ Token counters reset.")
