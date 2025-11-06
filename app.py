from flask import Flask, render_template, jsonify, request, redirect, url_for
from apscheduler.schedulers.background import BackgroundScheduler
import utils.price_fetcher as pf
import utils.logger
import json
import os
from datetime import datetime
import logging

BASE_DIR = os.path.dirname(__file__)
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

app = Flask(__name__, static_folder="static", template_folder="templates")

logger = utils.logger.setup_logger()

def load_config():
    with open(CONFIG_PATH, "r") as f:
        cfg = json.load(f)
    # Override API key with env var if set
    if os.getenv('METALS_API_KEY'):
        cfg["api_key"] = os.getenv('METALS_API_KEY')
    return cfg

def save_config(cfg):
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2, default=str)

# Scheduled job: check prices hourly
def scheduled_check():
    try:
        cfg = load_config()
        if cfg.get("mode") != "dynamic":
            return
        api_key = cfg.get("api_key")
        new_rates = pf.fetch_rates(api_key, cfg)
        last = cfg.get("last", {})
        updated, changed = pf.check_and_update(cfg, new_rates, cfg.get("update_threshold_percent", 5))
        if updated:
            save_config(cfg)
            logger.info("Scheduled update completed")
        else:
            logger.info("Scheduled check: no update needed")
    except Exception as e:
        logger.error(f"Scheduled check failed: {str(e)}")

# Start scheduler
scheduler = BackgroundScheduler()
scheduler.add_job(func=scheduled_check, trigger="interval", hours=24)
scheduler.start()

@app.route("/")
def index():
    cfg = load_config()
    last = cfg.get("last", {})
    categories_config = cfg.get("categories", [])
    categories = []
    for cat in categories_config:
        price = pf.apply_category_formula(cat["id"], last, categories_config)
        categories.append({"id": cat["id"], "name": cat["name"], "price": price})
    # Fallback if no config categories
    if not categories:
        for i in range(1,6):
            price = pf.apply_category_formula(i, last)
            categories.append({"id": i, "name": f"Category {i}", "price": price})
    return render_template("index.html", mode=cfg.get("mode"), last=last, categories=categories, config=cfg)

# API endpoints
@app.route("/api/prices", methods=["GET"])
def api_prices():
    logger.info("API: Fetching prices")
    cfg = load_config()
    return jsonify(cfg.get("last", {}))

@app.route("/api/update", methods=["POST"])
def api_update():
    logger.info("API: Update requested")
    cfg = load_config()
    force = request.args.get("force", "0") == "1"
    api_key = cfg.get("api_key")
    try:
        new_rates = pf.fetch_rates(api_key, cfg)
        updated, changed = pf.check_and_update(cfg, new_rates, cfg.get("update_threshold_percent", 5), force=force)
        if updated:
            save_config(cfg)
        logger.info(f"API update: updated={updated}, changed={changed}%")
        return jsonify({"ok": True, "updated": updated, "changed_percent": changed})
    except Exception as e:
        logger.error(f"API update failed: {str(e)}")
        return jsonify({"ok": False, "error": "API fetch failed", "details": str(e)}), 500

@app.route("/api/toggle", methods=["POST"])
def api_toggle():
    logger.info("API: Mode toggle requested")
    cfg = load_config()
    new_mode = request.json.get("mode")
    if new_mode not in ["dynamic","manual"]:
        logger.warning(f"Invalid mode: {new_mode}")
        return jsonify({"ok": False, "error": "invalid mode"}), 400
    cfg["mode"] = new_mode
    save_config(cfg)
    logger.info(f"Mode changed to {new_mode}")
    return jsonify({"ok": True, "mode": new_mode})

@app.route("/admin", methods=["GET","POST"])
def admin():
    cfg = load_config()
    if request.method == "POST":
        try:
            gold = float(request.form.get("gold_per_10g"))
            silver = float(request.form.get("silver_per_kg"))
            if gold <= 0 or silver <= 0:
                return render_template("admin.html", cfg=cfg, error="Prices must be positive numbers.")
            cfg["last"]["gold_per_10g"] = gold
            cfg["last"]["silver_per_kg"] = silver
            cfg["last"]["timestamp"] = datetime.utcnow().isoformat()
            cfg["mode"] = "manual"
            save_config(cfg)
            logger.info(f"Manual prices updated: gold={gold}, silver={silver}")
            return redirect(url_for("index"))
        except ValueError:
            return render_template("admin.html", cfg=cfg, error="Invalid number format.")
    return render_template("admin.html", cfg=cfg)

@app.errorhandler(500)
def internal_error(error):
    logger.error(f"Internal error: {str(error)}")
    return "Internal server error", 500

if __name__ == "__main__":
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=True, host='0.0.0.0', port=port)
