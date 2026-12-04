"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const PublishingLedger = require("../models/PublishingLedger");

test("publishing ledger enforces one record per content and platform", () => {
  const indexes = PublishingLedger.schema.indexes();
  const claimIndex = indexes.find(([keys, options]) =>
    keys.contentId === 1 && keys.platform === 1 && options.unique === true
  );

  assert.ok(claimIndex, "unique { contentId: 1, platform: 1 } index must exist");
});

test("publishing ledger only accepts supported social platforms and safe states", () => {
  const platformPath = PublishingLedger.schema.path("platform");
  const statusPath = PublishingLedger.schema.path("status");

  assert.deepEqual(platformPath.enumValues, ["facebook", "instagram"]);
  assert.deepEqual(statusPath.enumValues, ["publishing", "confirmed", "uncertain"]);
});

test("publishing ledger stores enough information to reconcile a confirmed post", () => {
  for (const field of ["contentId", "platform", "status", "postId", "publishedUrl", "startedAt", "confirmedAt"]) {
    assert.ok(PublishingLedger.schema.path(field), `missing ledger field: ${field}`);
  }
});
