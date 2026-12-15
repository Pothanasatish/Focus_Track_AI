/**
 * Automated unit tests for Browser-Team-Project/background.js (Phase 4).
 * Uses Node.js built-in assert + mocked chrome.* and fetch() APIs.
 */

const assert = require("node:assert/strict");
const path = require("node:path");

// Mock chrome.* APIs in memory before requiring background.js
const storageData = {};
global.chrome = {
    storage: {
        local: {
            get(keys, cb) {
                const out = {};
                const list = Array.isArray(keys) ? keys : [keys];
                for (const k of list) {
                    if (k in storageData) out[k] = storageData[k];
                }
                cb(out);
            },
            set(obj, cb) {
                Object.assign(storageData, obj);
                if (cb) cb();
            }
        }
    },
    idle: {
        setDetectionInterval() {},
        onStateChanged: { addListener() {} }
    },
    tabs: {
        onActivated: { addListener() {} },
        onUpdated: { addListener() {} },
        query(_q, cb) { cb([]); }
    }
};

let fetchCalls = [];
let fetchBehavior = async () => ({
    ok: true,
    status: 200,
    json: async () => ({ status: "accepted", accepted_count: 1 })
});
global.fetch = async (url, options) => {
    fetchCalls.push({ url, options });
    return fetchBehavior(url, options);
};

const bg = require(path.resolve(__dirname, "..", "Browser-Team-Project", "background.js"));

async function runTests() {
    // 1. Existing monitoring works even when receiver is offline
    fetchBehavior = async () => { throw new Error("ECONNREFUSED"); };
    storageData.focusTrackPairingToken = "test-token-abc";

    bg.logSession({ url: "https://github.com/user/secret-repo?token=123", title: "Secret Repo" }, "TAB_SWITCH");
    await new Promise((r) => setTimeout(r, 20));
    bg.logSession({ url: "https://docs.python.org/3/", title: "Python Docs" }, "TAB_SWITCH");
    await new Promise((r) => setTimeout(r, 30));

    const exported = JSON.parse(bg.exportTelemetryJSON());
    assert.equal(exported.activityLog.length, 1);
    assert.equal(exported.activityLog[0].domain, "github.com");
    assert.equal(exported.activityLog[0].category, "Development");

    // 2. Retry queue persisted in chrome.storage.local when receiver was offline
    assert.equal(storageData.pendingTelemetryQueue.length, 1);
    assert.equal(storageData.focusTrackSyncStatus.state, "offline");
    // Privacy: url and website must NOT be in synced payload
    const queued = storageData.pendingTelemetryQueue[0];
    assert.equal("url" in queued, false);
    assert.equal("website" in queued, false);

    // 3. Retry after receiver comes back online -> delivers & clears queue
    fetchCalls = [];
    fetchBehavior = async () => ({
        ok: true,
        status: 200,
        json: async () => ({ status: "accepted", accepted_count: 1 })
    });

    const flushRes = await bg.flushTelemetryQueue();
    assert.equal(flushRes.status, "accepted");
    assert.equal(fetchCalls.length, 1);
    assert.equal(fetchCalls[0].options.headers["X-FocusTrack-Token"], "test-token-abc");
    assert.equal(storageData.pendingTelemetryQueue.length, 0);
    assert.equal(storageData.focusTrackSyncStatus.state, "synced");

    // 4. No duplicate transmission after acknowledgement
    fetchCalls = [];
    const secondFlush = await bg.flushTelemetryQueue();
    assert.equal(secondFlush.status, "empty");
    assert.equal(fetchCalls.length, 0);

    console.log("All 4 Browser Extension JS test scenarios PASSED.");
}

runTests()
    .then(() => process.exit(0))
    .catch((err) => {
        console.error(err);
        process.exit(1);
    });
