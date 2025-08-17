import os
import sys
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash
from dotenv import load_dotenv

# Ensure env is loaded for API keys
load_dotenv()

# Make sure the 'src' directory is on sys.path so imports like 'from utils import ...' work
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

# Import the core runner from existing CLI using project-native import style
from main import run_hedge_fund
from utils.analysts import ANALYST_ORDER
from llm.models import LLM_ORDER, get_model_info

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")


@app.get("/")
def index():
    # Pre-select all analysts by default
    analyst_choices = [(display, value) for display, value in ANALYST_ORDER]
    models = LLM_ORDER
    return render_template(
        "index.html",
        analyst_choices=analyst_choices,
        models=models,
    )


@app.post("/run")
def run():
    form = request.form
    tickers_raw = form.get("tickers", "").strip()
    start_date = form.get("start_date") or None
    end_date = form.get("end_date") or None
    show_reasoning = form.get("show_reasoning") == "on"
    model_name = form.get("model_name") or "gpt-4o"

    selected_analysts = form.getlist("analysts")
    if not selected_analysts:
        flash("Please select at least one analyst.", "error")
        return redirect(url_for("index"))

    if not tickers_raw:
        flash("Please enter at least one ticker.", "error")
        return redirect(url_for("index"))

    tickers = [t.strip().upper() for t in tickers_raw.split(",") if t.strip()]

    # Dates
    if end_date:
        try:
            datetime.strptime(end_date, "%Y-%m-%d")
        except ValueError:
            flash("End date must be YYYY-MM-DD.", "error")
            return redirect(url_for("index"))
    else:
        end_date = datetime.now().strftime("%Y-%m-%d")

    if start_date:
        try:
            datetime.strptime(start_date, "%Y-%m-%d")
        except ValueError:
            flash("Start date must be YYYY-MM-DD.", "error")
            return redirect(url_for("index"))
    else:
        # 3 months earlier
        from dateutil.relativedelta import relativedelta
        end_date_obj = datetime.strptime(end_date, "%Y-%m-%d")
        start_date = (end_date_obj - relativedelta(months=3)).strftime("%Y-%m-%d")

    # Model provider info
    model_info = get_model_info(model_name)
    model_provider = model_info.provider.value if model_info else "OpenAI"

    # Portfolio structure identical to CLI
    portfolio = {
        "cash": float(form.get("initial_cash", 100000) or 100000),
        "margin_requirement": float(form.get("margin_requirement", 0) or 0),
        "margin_used": 0.0,
        "positions": {ticker: {
            "long": 0,
            "short": 0,
            "long_cost_basis": 0.0,
            "short_cost_basis": 0.0,
            "short_margin_used": 0.0,
        } for ticker in tickers},
        "realized_gains": {ticker: {"long": 0.0, "short": 0.0} for ticker in tickers}
    }

    try:
        result = run_hedge_fund(
            tickers=tickers,
            start_date=start_date,
            end_date=end_date,
            portfolio=portfolio,
            show_reasoning=show_reasoning,
            selected_analysts=selected_analysts,
            model_name=model_name,
            model_provider=model_provider,
        )
    except Exception as e:
        flash(f"Error running hedge fund: {str(e)}", "error")
        return redirect(url_for("index"))

    return render_template(
        "results.html",
        result=result,
        tickers=tickers,
        start_date=start_date,
        end_date=end_date,
        model_name=model_name,
        model_provider=model_provider,
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=True)
