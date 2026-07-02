import streamlit as st
import requests
import os

# API URL — change this to your deployed URL after deployment
API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(
    page_title="SaveSmart Agent",
    page_icon="💰",
    layout="wide"
)

st.title("💰 SaveSmart Agent")
st.caption(f"Powered by API at: {API_URL}")

st.divider()

# Check API health
try:
    health = requests.get(f"{API_URL}/health", timeout=5)
    if health.status_code == 200:
        st.success("✅ API Connected")
    else:
        st.error("❌ API Error")
except:
    st.error("❌ API Offline — make sure api.py is running")

st.divider()

# Session state
if "stage" not in st.session_state:
    st.session_state.stage = "input"
if "goal" not in st.session_state:
    st.session_state.goal = ""
if "actions" not in st.session_state:
    st.session_state.actions = []
if "current_idx" not in st.session_state:
    st.session_state.current_idx = 0
if "completed" not in st.session_state:
    st.session_state.completed = []
if "action_results" not in st.session_state:
    st.session_state.action_results = {}


# --- STAGE 1: Input ---
if st.session_state.stage == "input":
    st.subheader("What would you like the agent to do?")

    goal = st.text_input(
        "Enter your goal",
        placeholder="e.g. Research the best savings accounts and draft an email summary",
        label_visibility="collapsed"
    )

    st.caption("Try: 'Find the best ways to save on groceries in San Diego and draft a savings plan'")

    if st.button("Plan Actions →", type="primary") and goal:
        with st.spinner("Planning..."):
            response = requests.post(f"{API_URL}/plan", json={"goal": goal})
            if response.status_code == 200:
                data = response.json()
                st.session_state.goal = goal
                st.session_state.actions = data["actions"]
                st.session_state.stage = "review"
                st.rerun()
            else:
                st.error(f"API error: {response.text}")


# --- STAGE 2: Review Plan ---
elif st.session_state.stage == "review":
    st.subheader(f"📋 Goal: {st.session_state.goal}")
    st.write("Review the plan before executing:")

    risk_colors = {"low": "🟢", "medium": "🟡", "high": "🔴"}

    for i, action in enumerate(st.session_state.actions):
        risk_emoji = risk_colors.get(action["risk_level"], "⚪")
        approval_tag = "⚠️ Requires approval" if action["requires_approval"] else "✅ Auto-executes"

        with st.expander(f"Step {i+1}: {action['description']}", expanded=True):
            col1, col2 = st.columns(2)
            with col1:
                st.write(f"**Risk:** {risk_emoji} {action['risk_level'].upper()}")
            with col2:
                st.write(f"**Approval:** {approval_tag}")
            st.write(f"**Reason:** {action['reason']}")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("▶️ Start Executing", type="primary", use_container_width=True):
            st.session_state.stage = "executing"
            st.session_state.current_idx = 0
            st.rerun()
    with col2:
        if st.button("← Start Over", use_container_width=True):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()


# --- STAGE 3: Executing ---
elif st.session_state.stage == "executing":
    st.subheader(f"📋 Goal: {st.session_state.goal}")

    actions = st.session_state.actions
    current_idx = st.session_state.current_idx
    risk_colors = {"low": "🟢", "medium": "🟡", "high": "🔴"}

    # Show completed
    if st.session_state.completed:
        st.write("**Completed Steps:**")
        for completed in st.session_state.completed:
            action = completed["action"]
            with st.expander(f"✅ Step {completed['step']}: {action['description']}"):
                st.write(completed["result"])
        st.divider()

    # Current action
    if current_idx < len(actions):
        action = actions[current_idx]
        risk_emoji = risk_colors.get(action["risk_level"], "⚪")

        st.write(f"**Current Step {current_idx + 1} of {len(actions)}:**")

        with st.container(border=True):
            st.write(f"### {risk_emoji} {action['description']}")
            st.write(f"**Risk:** {action['risk_level'].upper()} | **Reason:** {action['reason']}")

            action_key = f"action_{current_idx}"

            if action_key not in st.session_state.action_results:
                previous = "\n".join([c["result"] for c in st.session_state.completed])
                with st.spinner("Executing..."):
                    response = requests.post(f"{API_URL}/execute", json={
                        "goal": st.session_state.goal,
                        "action": action,
                        "previous_results": previous
                    })
                    if response.status_code == 200:
                        st.session_state.action_results[action_key] = response.json()
                    else:
                        st.error(f"API error: {response.text}")
                        st.stop()

            result_data = st.session_state.action_results[action_key]
            result = result_data.get("result", "")
            auto_executed = result_data.get("auto_executed", False)
            requires_approval = result_data.get("requires_approval", False)

            if auto_executed and not requires_approval:
                st.success("✅ Auto-executed (low risk)")
                st.write(result)
                if st.button("Continue →", type="primary"):
                    st.session_state.completed.append({
                        "step": current_idx + 1,
                        "action": action,
                        "result": result,
                        "approved": True
                    })
                    st.session_state.current_idx += 1
                    st.rerun()
            else:
                st.warning("⚠️ This action requires your approval")
                st.write("**Here's what the agent will do:**")
                st.write(result)

                col1, col2 = st.columns(2)
                with col1:
                    if st.button("✅ Approve & Execute", type="primary", use_container_width=True):
                        st.session_state.completed.append({
                            "step": current_idx + 1,
                            "action": action,
                            "result": result,
                            "approved": True
                        })
                        st.session_state.current_idx += 1
                        st.rerun()
                with col2:
                    if st.button("❌ Skip", use_container_width=True):
                        st.session_state.completed.append({
                            "step": current_idx + 1,
                            "action": action,
                            "result": "Skipped",
                            "approved": False
                        })
                        st.session_state.current_idx += 1
                        st.rerun()
    else:
        st.session_state.stage = "complete"
        st.rerun()


# --- STAGE 4: Complete ---
elif st.session_state.stage == "complete":
    st.subheader(f"✅ Complete: {st.session_state.goal}")

    with st.spinner("Generating summary..."):
        response = requests.post(f"{API_URL}/synthesize", json={
            "goal": st.session_state.goal,
            "completed_actions": st.session_state.completed
        })
        if response.status_code == 200:
            summary = response.json()["summary"]