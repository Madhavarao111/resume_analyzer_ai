const button = document.getElementById("pay");
const message = document.getElementById("payment-status");
let pending = null;

async function post(path, body = {}) {
  const response = await fetch(path, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok) {
    throw new Error(typeof result.detail === "string" ? result.detail : "Request failed.");
  }
  return result;
}

function resetButton(error = "") {
  message.textContent = error;
  button.disabled = false;
  button.textContent = pending ? "Retry verification" : "Pay ₹99 with Razorpay";
}

async function verify(payment) {
  pending = payment;
  button.disabled = true;
  button.textContent = "Verifying payment…";
  try {
    const result = await post("/verify-payment", payment);
    if (result.success) window.location.assign("/payment-success");
    else resetButton("Please retry verification or contact support.");
  } catch (error) {
    resetButton(error.message + " Keep this page open and retry verification.");
  }
}

button.onclick = async () => {
  if (pending) return verify(pending);
  if (!window.Razorpay) return resetButton("Checkout did not load. Reload this page and try again.");
  button.disabled = true;
  button.textContent = "Opening checkout…";
  message.textContent = "";
  try {
    const order = await post("/create-order");
    const checkout = new Razorpay({
      key: order.key,
      amount: order.amount,
      currency: order.currency,
      order_id: order.order_id,
      name: "ResumeAI",
      description: "ResumeAI Pro",
      prefill: {name: button.dataset.name, email: button.dataset.email},
      theme: {color: "#2a5bf2"},
      handler: verify,
      modal: {ondismiss: () => resetButton()},
    });
    checkout.open();
  } catch (error) {
    resetButton(error.message);
  }
};
