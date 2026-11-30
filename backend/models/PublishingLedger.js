const mongoose = require("mongoose");

const publishingLedgerSchema = new mongoose.Schema(
  {
    key: { type: String, required: true, unique: true },
    contentId: { type: mongoose.Schema.Types.ObjectId, ref: "Content", required: true },
    productId: { type: mongoose.Schema.Types.ObjectId, ref: "Product", default: null },
    platform: { type: String, enum: ["facebook", "instagram"], required: true },
    status: { type: String, enum: ["publishing", "confirmed", "uncertain"], required: true, default: "publishing" },
    postId: { type: String, default: "" },
    publishedUrl: { type: String, default: "" },
    startedAt: { type: Date, default: Date.now },
    confirmedAt: { type: Date, default: null },
    lastError: { type: String, default: "" },
  },
  { timestamps: true }
);

publishingLedgerSchema.index({ contentId: 1, platform: 1 }, { unique: true });
publishingLedgerSchema.index({ status: 1, startedAt: 1 });

module.exports = mongoose.model("PublishingLedger", publishingLedgerSchema);
