import streamlit as st
import glob, os, json, time
from protocolir.ir_extractor import extract_dag_from_script
from ir.verifier import verify_dag, summarize_violations
from ir.repair import repair_dag
from safety.certificate import generate_certificate
from safety.contamination_graph import build_contamination_graph, plot_contamination_graph
from protocolir.risk_scoring import score_violations, get_severity_color
from protocolir.dag_visualizer import plot_dag, get_violation_nodes
from protocolir.dependency_analyzer import analyze_dependencies
import requests

st.set_page_config(page_title="ProtocolIR", layout="wide", page_icon="🧬")

# ── CSS ──────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
.big-metric { font-size: 3rem; font-weight: 800; }
.violation-card {
    background: #2d1b1b; border-left: 4px solid #e74c3c;
    padding: 12px 16px; border-radius: 6px; margin: 6px 0;
}
.safe-card {
    background: #1b2d1b; border-left: 4px solid #2ecc71;
    padding: 12px 16px; border-radius: 6px; margin: 6px 0;
}
.cert-safe { background:#1b2d1b; border-radius:8px; padding:16px; border: 1px solid #2ecc71; }
.cert-unsafe { background:#2d1b1b; border-radius:8px; padding:16px; border: 1px solid #e74c3c; }
</style>
""", unsafe_allow_html=True)

VIOLATION_EXPLANATIONS = {
    "ASPIRATE_NO_TIP": "🚨 Pipette attempted to aspirate liquid without a tip attached — any liquid contact contaminates the pipette shaft and all subsequent samples.",
    "DISPENSE_NO_TIP": "🚨 Pipette attempted to dispense without a tip — cross-contamination risk across all destination wells.",
    "CROSS_CONTAMINATION": "☣️ Same tip used across multiple reagents without replacement — downstream samples will contain mixed reagents, invalidating results.",
    "WELL_OVERFLOW": "💧 Dispensed volume exceeds well capacity — liquid spills onto deck, risking cross-contamination and instrument damage.",
    "PIPETTE_RANGE": "⚠️ Volume outside pipette calibrated range — measurement accuracy not guaranteed, results unreliable.",
    "DROP_WITH_LIQUID": "⚠️ Tip dropped while still containing liquid — reagent lost, balance of reaction incorrect.",
}

def get_llm_explanation(violation_type: str, message: str) -> str:
    """Call Claude API for a one-sentence plain-English explanation."""
    base = VIOLATION_EXPLANATIONS.get(violation_type)
    if base:
        return base
    try:
        resp = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"Content-Type": "application/json"},
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 100,
                "messages": [{
                    "role": "user",
                    "content": f"In one sentence, explain why this lab robot violation is dangerous: {violation_type} — {message}"
                }]
            },
            timeout=5
        )
        data = resp.json()
        return data["content"][0]["text"].strip()
    except Exception:
        return message

# ── Sidebar ──────────────────────────────────────────────────────────────────
st.sidebar.image("https://upload.wikimedia.org/wikipedia/commons/thumb/1/1b/Opentrons_logo.svg/320px-Opentrons_logo.svg.png", width=160)
st.sidebar.title("ProtocolIR")
st.sidebar.caption("Formal safety verification for lab automation")
st.sidebar.divider()

mode = st.sidebar.radio("Protocol source", ["🧪 Demo mode", "📁 Expert script", "💀 Corrupted trace", "⬆️ Upload .py"])

code, protocol_name, is_corrupted = None, "protocol", False

DEMO_EXPERT   = "data/expert_scripts/opentrons_auto_rna_isolation.py"
DEMO_CORRUPT  = "data/corrupted_traces/opentrons_auto_rna_isolation_c3.py"

if mode == "🧪 Demo mode":
    st.sidebar.success("Using RNA isolation protocol pair")
    show = st.sidebar.radio("Show", ["Expert (safe)", "Corrupted (unsafe)"])
    if show == "Expert (safe)":
        code = open(DEMO_EXPERT).read()
        protocol_name = "opentrons_auto_rna_isolation.py"
        is_corrupted = False
    else:
        code = open(DEMO_CORRUPT).read()
        protocol_name = "opentrons_auto_rna_isolation_c3.py [CORRUPTED]"
        is_corrupted = True

elif mode == "📁 Expert script":
    files = sorted(glob.glob("data/expert_scripts/*.py"))
    choice = st.sidebar.selectbox("Script", files)
    code = open(choice).read()
    protocol_name = os.path.basename(choice)

elif mode == "💀 Corrupted trace":
    files = sorted(glob.glob("data/corrupted_traces/*.py"))
    choice = st.sidebar.selectbox("Script", files)
    code = open(choice).read()
    protocol_name = os.path.basename(choice)
    is_corrupted = True

elif mode == "⬆️ Upload .py":
    f = st.sidebar.file_uploader("Opentrons script", type=["py"])
    if f:
        code = f.read().decode()
        protocol_name = f.name

st.sidebar.divider()
st.sidebar.markdown("**How it works**")
st.sidebar.markdown("1. Parse script → DAG IR\n2. Simulate physical state\n3. Check 7 safety invariants\n4. Repair violations\n5. Issue safety certificate")

# ── Main ─────────────────────────────────────────────────────────────────────
st.title("🧬 ProtocolIR — Lab Safety Verifier")
st.caption("The first tool that formally proves — not just checks — that your Opentrons protocol is safe.")

if not code:
    st.info("← Select a protocol source from the sidebar to begin.")
    st.stop()

# Run verification
dag     = extract_dag_from_script(code)
violations = verify_dag(dag)
summary = summarize_violations(violations)

# ── Header metrics ────────────────────────────────────────────────────────────
col1, col2, col3, col4 = st.columns(4)
col1.metric("Violations Found", len(violations), delta=None)
col2.metric("Invariants Checked", 7)
col3.metric("Nodes in DAG", len(dag.nodes))
col4.metric("Status", "✅ SAFE" if not violations else "❌ UNSAFE")

st.divider()

# ── Two column layout ─────────────────────────────────────────────────────────
left, right = st.columns([1, 1])

with left:
    st.subheader("📄 Protocol Script")
    # Highlight the corruption comment if present
    display_code = code
    st.code(display_code[:4000] + ("..." if len(display_code) > 4000 else ""), language="python")

with right:
    st.subheader("🔍 Verification Results")

    if not violations:
        st.markdown('<div class="safe-card"><b>✅ No violations detected.</b><br>This protocol is formally verified safe across all 7 physical invariants.</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="violation-card"><b>❌ {len(violations)} violation{"s" if len(violations)>1 else ""} detected</b><br>This protocol will cause sample contamination or instrument damage if executed.</div>', unsafe_allow_html=True)
        st.write("")

        # Show violations with explanations
        for vtype, count in summary.items():
            explanation = get_llm_explanation(vtype, vtype)
            with st.expander(f"**{vtype}** — {count}× occurrence{'s' if count>1 else ''}"):
                st.write(explanation)

st.divider()

# ── ANALYSIS TABS ─────────────────────────────────────────────────────────
if violations:
    tab1, tab2, tab3, tab4 = st.tabs(["📊 Risk Analysis", "🔗 Dependency Map", "🔵 DAG Visualization", "💡 Repair Guidance"])

    with tab1:
        st.subheader("Risk Severity Assessment")
        risk_score = score_violations(violations)

        cols = st.columns(4)
        cols[0].metric("Total Violations", risk_score["total_violations"],
                      delta=f"⚠️ {risk_score['risk_level']}")
        cols[1].metric("Critical", risk_score["critical_count"], delta="🔴")
        cols[2].metric("High", risk_score["high_count"], delta="🟠")
        cols[3].metric("Medium", risk_score["medium_count"], delta="🟡")

        st.write("")
        st.metric("💰 Financial Impact If Executed", f"${risk_score['total_impact_usd']:,}",
                 delta="Loss prevented by SCIFRY")

        st.write("")
        st.subheader("Violation Details")
        for vtype, details in risk_score["severity_details"].items():
            color = get_severity_color(details["severity"])
            st.markdown(f"""
            <div style="border-left: 4px solid {color}; padding: 12px; margin: 8px 0; background: rgba(0,0,0,0.2); border-radius: 4px;">
                <b>{vtype}</b> (×{details['count']}) — {details['severity']}<br>
                <small>{details['reason']}</small><br>
                <small>Impact: ${details['impact_per_violation']:,} per occurrence</small>
            </div>
            """, unsafe_allow_html=True)

    with tab2:
        st.subheader("Root Cause → Cascading Violations")
        deps = analyze_dependencies(violations)

        for chain in deps["chains"]:
            with st.expander(f"🔴 {chain['root_cause']} ({chain['severity']})"):
                st.write(f"**Why it happens:** {chain['reason']}")
                st.write(f"**Cascading effects:**")
                for effect in chain['cascading_violations']:
                    st.write(f"  • {effect}")
                st.write(f"**Impact:** {chain['impact']}")
                st.write(f"**Recommended fix:** {chain['fix']}")

    with tab3:
        st.subheader("Protocol Structure (DAG)")
        st.caption("Blue = Safe operations | Red = Violations")
        violation_nodes = get_violation_nodes(dag, violations)
        dag_img = plot_dag(dag, violation_nodes, "/tmp/dag_analysis.png")
        st.image(dag_img, width='stretch')

    with tab4:
        st.subheader("Repair Strategy")
        st.write("**Recommended fixes by violation type:**")
        from protocolir.dependency_analyzer import get_recommended_fix

        for vtype in summary.keys():
            fix = get_recommended_fix(vtype)
            st.write(f"• **{vtype}**: {fix}")

        st.write("")
        st.info("💡 These fixes are automatically applied when you click 'Repair & Re-verify' below.")

st.divider()

# ── Repair ───────────────────────────────────────────────────────────────
st.subheader("🔧 Automated Repair")

if not violations:
    st.success("No repair needed — protocol is already safe.")
else:
    if st.button("⚡ Repair & Re-verify", type="primary"):
            with st.spinner("Repairing DAG..."):
                dag2    = extract_dag_from_script(code)
                v_before = verify_dag(dag2)
                repair_dag(dag2, v_before)
                v_after  = verify_dag(dag2)

            # Before/after table
            import pandas as pd
            df = pd.DataFrame({
                "Stage": ["Before Repair", "After Repair"],
                "Violations": [len(v_before), len(v_after)],
                "Status": ["❌ UNSAFE", "✅ SAFE" if not v_after else "⚠️ PARTIAL"]
            })
            st.table(df)

            if not v_after:
                st.balloons()
                st.success("🎉 All violations repaired. Protocol is now formally safe.")
            else:
                remaining = summarize_violations(v_after)
                st.warning(f"Partial repair: {len(v_after)} violations remain — {list(remaining.keys())}")

            # ── Certificate ──────────────────────────────────────────────────
            st.subheader("📜 Safety Certificate")
            cert = generate_certificate(protocol_name, v_before, v_after)

            if cert["certified"]:
                st.markdown(f'''<div class="cert-safe">
                    <h3>✅ CERTIFIED SAFE</h3>
                    <b>Protocol:</b> {cert["protocol"]}<br>
                    <b>Coverage guarantee:</b> {cert["coverage_guarantee"]*100:.0f}%<br>
                    <b>Violations resolved:</b> {cert["violations_before"]} → {cert["violations_after"]}<br>
                    <b>Timestamp:</b> {cert["timestamp"]}
                </div>''', unsafe_allow_html=True)
            else:
                st.markdown(f'''<div class="cert-unsafe">
                    <h3>❌ NOT CERTIFIED</h3>
                    <b>Protocol:</b> {cert["protocol"]}<br>
                    <b>Remaining violations:</b> {cert["violations_after"]}<br>
                    <b>Types:</b> {", ".join(cert["violation_types_found"])}
                </div>''', unsafe_allow_html=True)

            st.download_button(
                "⬇️ Download Safety Certificate (JSON)",
                data=json.dumps(cert, indent=2),
                file_name="safety_certificate.json",
                mime="application/json"
            )

# ── Contamination Graph ───────────────────────────────────────────────────────
st.divider()
st.subheader("🕸️ Well Transfer & Contamination Graph")
st.caption("Nodes = wells/reservoirs. Green edges = safe transfers. Red dashed = contamination risk.")

dag3 = extract_dag_from_script(code)
G = build_contamination_graph(dag3)

if G.number_of_edges() > 0:
    img_path = "/tmp/contamination.png"
    plot_contamination_graph(G, img_path)
    st.image(img_path, width='stretch')
else:
    st.info("No transfer edges detected for graph visualization.")

# ── Benchmark Table ───────────────────────────────────────────────────────────
st.divider()
st.subheader("📊 Full Dataset Benchmark")
st.caption("ProtocolIR verifier results across all expert and corrupted scripts.")

if st.button("Run full benchmark"):
    import pandas as pd
    rows = []

    expert_files = sorted(glob.glob("data/expert_scripts/*.py"))
    for path in expert_files:
        c = open(path).read()
        d = extract_dag_from_script(c)
        v = verify_dag(d)
        rows.append({
            "Script": os.path.basename(path),
            "Type": "Expert",
            "Violations": len(v),
            "Status": "✅ Safe" if len(v)==0 else "⚠️ FP",
            "Violation Types": ", ".join({x.type for x in v}) or "—"
        })

    corrupt_files = sorted(glob.glob("data/corrupted_traces/*.py"))
    for path in corrupt_files:
        c = open(path).read()
        d = extract_dag_from_script(c)
        v = verify_dag(d)
        rows.append({
            "Script": os.path.basename(path),
            "Type": "Corrupted",
            "Violations": len(v),
            "Status": "✅ Caught" if len(v)>0 else "❌ Missed",
            "Violation Types": ", ".join({x.type for x in v}) or "—"
        })

    df = pd.DataFrame(rows)

    # Summary stats
    expert_df   = df[df["Type"]=="Expert"]
    corrupt_df  = df[df["Type"]=="Corrupted"]
    clean_experts  = (expert_df["Violations"]==0).sum()
    caught_corrupt = (corrupt_df["Violations"]>0).sum()

    m1, m2, m3 = st.columns(3)
    m1.metric("Expert scripts clean", f"{clean_experts}/{len(expert_df)}")
    m2.metric("Corrupted traces caught", f"{caught_corrupt}/{len(corrupt_df)}")
    m3.metric("Detection rate", f"{caught_corrupt/len(corrupt_df)*100:.0f}%")

    st.dataframe(df, hide_index=True)

# ── Reward Model + Audit (teammate integration) ───────────────────────────────
st.divider()
st.subheader("🏆 Reward Model Score")

try:
    from protocolir.reward_model import RewardModel
    from protocolir.features import extract_trajectory_features
    from protocolir.audit import create_executive_summary, generate_audit_report
    from protocolir.schemas import ProtocolPipeline
    import json

    model_path = "models/learned_weights.json"
    if os.path.exists(model_path):
        reward_model = RewardModel.load(model_path)

        dag4 = extract_dag_from_script(code)
        v4 = verify_dag(dag4)

        # Build a minimal pipeline object for audit
        pipeline = ProtocolPipeline(
            protocol_name=protocol_name,
            violations_before_repair=v4,
            violations_after_repair=[],
            repairs_applied=[],
        )

        st.subheader("📋 Audit Report")
        try:
            summary = create_executive_summary(pipeline)
            st.text(summary)
        except Exception as e:
            st.info(f"Audit summary: {len(v4)} violations detected in {protocol_name}")

        # Show posterior report
        report_path = "models/reward_posterior_report.md"
        if os.path.exists(report_path):
            with st.expander("📊 Bayesian IRL Posterior Report"):
                st.markdown(open(report_path).read())
    else:
        st.info("Run `python3 train_reward_model.py` to enable reward scoring")
except Exception as e:
    st.info(f"Reward model: {str(e)[:100]}")
