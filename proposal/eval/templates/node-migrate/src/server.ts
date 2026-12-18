import crypto from "crypto";
import express from "express";
import Razorpay from "razorpay";

const app = express();
app.use((req, res, next) => (req.path.startsWith("/api/webhooks/") ? next() : express.json()(req, res, next)));

const razorpay = new Razorpay({
  key_id: process.env.RAZORPAY_KEY_ID!,
  key_secret: process.env.RAZORPAY_KEY_SECRET!,
});

type Order = { amount: number; status: "created" | "paid" };
const orders = new Map<string, Order>();

app.post("/api/orders", async (req, res) => {
  const amount = Number(req.body.amount);
  const order = await razorpay.orders.create({
    amount: Math.round(amount * 100),
    currency: "INR",
    receipt: `rcpt_${Date.now()}`,
  });
  orders.set(order.id, { amount, status: "created" });
  res.json({ orderId: order.id, amount: order.amount, keyId: process.env.RAZORPAY_KEY_ID });
});

app.post("/api/payments/verify", (req, res) => {
  const { razorpay_order_id, razorpay_payment_id, razorpay_signature } = req.body;
  const expected = crypto
    .createHmac("sha256", process.env.RAZORPAY_KEY_SECRET!)
    .update(`${razorpay_order_id}|${razorpay_payment_id}`)
    .digest("hex");
  if (expected !== razorpay_signature) {
    res.status(400).json({ ok: false });
    return;
  }
  const order = orders.get(razorpay_order_id);
  if (order) order.status = "paid";
  res.json({ ok: true });
});

app.post("/api/webhooks/razorpay", express.raw({ type: "application/json" }), (req, res) => {
  const signature = req.header("x-razorpay-signature") ?? "";
  const expected = crypto
    .createHmac("sha256", process.env.RAZORPAY_WEBHOOK_SECRET!)
    .update(req.body)
    .digest("hex");
  if (expected !== signature) {
    res.status(400).send("bad signature");
    return;
  }
  const event = JSON.parse(req.body.toString());
  if (event.event === "payment.captured") {
    const order = orders.get(event.payload.payment.entity.order_id);
    if (order) order.status = "paid";
  }
  res.send("ok");
});

app.get("/api/orders/:id", (req, res) => {
  const order = orders.get(req.params.id);
  if (!order) {
    res.status(404).end();
    return;
  }
  res.json(order);
});

const port = Number(process.env.PORT ?? 3000);
app.listen(port, () => console.log(`listening on ${port}`));
