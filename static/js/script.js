document.addEventListener("DOMContentLoaded", function(){
  const modeSelect = document.getElementById("modeSelect");
  const updateNow = document.getElementById("updateNow");

  let pollInterval;

  modeSelect && modeSelect.addEventListener("change", async function(){
    const mode = this.value;
    const res = await fetch("/api/toggle", {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({mode})
    });
    const json = await res.json();
    if(json.ok){
      // Update the select value to reflect the change
      this.value = json.mode;
      // Show success message
      showMessage("Mode changed to " + json.mode, "success");
      // Start or stop polling based on mode
      if (json.mode === "dynamic") {
        startPolling();
      } else {
        stopPolling();
      }
    } else {
      alert("Toggle failed: " + json.error);
      // Revert the select
      this.value = window.APP.mode;
    }
  });

  updateNow && updateNow.addEventListener("click", async function(){
    this.disabled = true;
    this.innerText = "Updating...";
    try{
      const res = await fetch("/api/update?force=1", { method: "POST" });
      const data = await res.json();
      if(data.ok){
        showMessage("Prices updated successfully", "success");
        updatePrices(data.last || await fetchPrices());
      } else {
        showMessage("Update failed: " + data.error, "error");
      }
    } catch(e){
      showMessage("Update error: " + e.message, "error");
    } finally {
      this.disabled = false;
      this.innerText = "Update Now";
    }
  });

  function showMessage(text, type) {
    const msg = document.createElement("div");
    msg.className = `fixed top-4 right-4 p-4 rounded text-white z-50 ${type === 'success' ? 'bg-green-600' : 'bg-red-600'}`;
    msg.innerText = text;
    document.body.appendChild(msg);
    setTimeout(() => msg.remove(), 3000);
  }

  async function fetchPrices() {
    try {
      const res = await fetch("/api/prices");
      if (res.ok) {
        return await res.json();
      }
    } catch (e) {
      console.error("Failed to fetch prices:", e);
    }
    return null;
  }

  function updatePrices(prices) {
    if (!prices) return;
    // Update gold price
    const goldEl = document.querySelector(".card:nth-child(1) .text-4xl");
    if (goldEl) goldEl.innerText = "₹ " + prices.gold_per_10g.toLocaleString();
    // Update silver price
    const silverEl = document.querySelector(".card:nth-child(2) .text-4xl");
    if (silverEl) silverEl.innerText = "₹ " + prices.silver_per_kg.toLocaleString();
    // Update category prices (assuming categories are in order)
    const categoryEls = document.querySelectorAll(".grid.grid-cols-1.sm-grid-cols-2.lg-grid-cols-3 .card .text-2xl");
    // Note: This assumes the categories are rendered in the same order as in config
    // For simplicity, we'll reload the page for category updates, but keep polling for main prices
  }

  function startPolling() {
    stopPolling(); // Clear any existing interval
    pollInterval = setInterval(async () => {
      const prices = await fetchPrices();
      if (prices) {
        updatePrices(prices);
      }
    }, 60000); // Poll every 60 seconds
  }

  function stopPolling() {
    if (pollInterval) {
      clearInterval(pollInterval);
      pollInterval = null;
    }
  }

  // Initialize polling if in dynamic mode
  if (window.APP && window.APP.mode === "dynamic") {
    startPolling();
  }
});
