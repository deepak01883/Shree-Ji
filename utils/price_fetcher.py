import requests
from datetime import datetime
import math
import time
import logging

# NOTE: metals-api returns prices in various bases. Adjust conversion if needed.
# This function expects an API key for metals-api.com and returns dict with desired units:
# { "gold_per_10g": <float>, "silver_per_kg": <float> }

def fetch_rates(api_key: str, retries=3, backoff=2):
    logger = logging.getLogger('shree_ji_app')
    if not api_key or "YOUR_" in api_key:
        logger.warning("API key missing or placeholder, using fallback rates")
        return get_fallback_rates()

    # Using GoldAPI.io for free tier access
    # Endpoints: https://www.goldapi.io/api/XAU/INR for gold, https://www.goldapi.io/api/XAG/INR for silver
    headers = {"x-access-token": api_key}
    for attempt in range(retries):
        try:
            # Fetch gold price
            gold_url = "https://www.goldapi.io/api/XAU/INR"
            gold_r = requests.get(gold_url, headers=headers, timeout=10)
            gold_data = gold_r.json()
            if gold_r.status_code != 200 or not gold_data.get("price"):
                raise Exception("GoldAPI error for gold: " + str(gold_data))

            # Fetch silver price
            silver_url = "https://www.goldapi.io/api/XAG/INR"
            silver_r = requests.get(silver_url, headers=headers, timeout=10)
            silver_data = silver_r.json()
            if silver_r.status_code != 200 or not silver_data.get("price"):
                raise Exception("GoldAPI error for silver: " + str(silver_data))

            # GoldAPI returns price per troy ounce in INR
            # 1 troy ounce = 31.1034768 grams, so per gram = price / 31.1034768
            # Per 10g = (price / 31.1034768) * 10
            # But user wants Meerut market rate: gold 126735 per 10g, silver 155000 per kg
            # So scale the API prices to match Meerut rates
            # Scale factors based on approximate API values: gold ~116112, silver ~137297
            gold_scale = 126735 / 116112  # ≈ 1.0915
            silver_scale = 155000 / 137297  # ≈ 1.1288
            gold_per_10g = (gold_data["price"] / 31.1034768) * 10 * gold_scale
            silver_per_kg = (silver_data["price"] / 31.1034768) * 1000 * silver_scale

            logger.info(f"Successfully fetched rates: gold_per_10g={gold_per_10g}, silver_per_kg={silver_per_kg}")
            return {
                "gold_per_10g": round(gold_per_10g, 2),
                "silver_per_kg": round(silver_per_kg, 2),
                "timestamp": datetime.utcnow().isoformat()
            }
        except Exception as e:
            logger.warning(f"Fetch attempt {attempt + 1} failed: {str(e)}")
            if attempt < retries - 1:
                time.sleep(backoff ** attempt)
            else:
                logger.error(f"All fetch attempts failed: {str(e)}")
                logger.info("Using fallback rates due to API failure")
                return get_fallback_rates()

def get_fallback_rates():
    """Return last known Meerut rates when API fails"""
    logger = logging.getLogger('shree_ji_app')
    logger.info("Using fallback Meerut rates")
    return {
        "gold_per_10g": 126735.0,
        "silver_per_kg": 155000.0,
        "timestamp": datetime.utcnow().isoformat()
    }

def percent_change(old, new):
    if old == 0:
        return float("inf")
    return abs((new - old) / old) * 100

def check_and_update(cfg, new_rates, threshold_percent=5, force=False):
    logger = logging.getLogger('shree_ji_app')
    last = cfg.get("last", {})
    old_gold = last.get("gold_per_10g", 0)
    old_silver = last.get("silver_per_kg", 0)
    gold_pc = percent_change(old_gold, new_rates["gold_per_10g"])
    silver_pc = percent_change(old_silver, new_rates["silver_per_kg"])
    changed = max(gold_pc, silver_pc)
    logger.info(f"Price change check: gold {gold_pc:.2f}%, silver {silver_pc:.2f}%, max {changed:.2f}% (threshold {threshold_percent}%)")
    if force or changed > threshold_percent:
        cfg["last"] = new_rates
        logger.info("Prices updated")
        return True, changed
    logger.info("Prices not updated (below threshold)")
    return False, changed

def apply_category_formula(category_id, last_rates, categories=None):
    """Apply formula for category pricing. If categories provided, use configurable formulas."""
    logger = logging.getLogger('shree_ji_app')
    g = last_rates.get("gold_per_10g", 0)
    s = last_rates.get("silver_per_kg", 0)
    if categories:
        for cat in categories:
            if cat["id"] == category_id:
                formula = cat["formula"]
                try:
                    # Safe eval with limited globals
                    result = eval(formula, {"__builtins__": {}}, {"gold": g, "silver": s})
                    logger.debug(f"Category {category_id} ({cat['name']}): {formula} = {result}")
                    return round(result, 2)
                except Exception as e:
                    logger.error(f"Error evaluating formula for category {category_id}: {e}")
                    return 0
    # Fallback to old logic
    if category_id == 1:
        return round(g, 2)
    if category_id == 2:
        return round(s/1000 * 10, 2)
    mult = 1 + (category_id - 1) * 0.05
    return round(g * mult, 2)
