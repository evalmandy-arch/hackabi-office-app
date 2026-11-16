// Collaboration provider for a standalone OpenDoc share link.
//
// A share link opens `<engine>/editor.html?room=wss://…/collab/rooms/<file>&
// document=<snapshot>&revision=<n>&awaitIdentity=1`. There is no host page
// behind that tab, so this file is the host: it supplies the engine's
// `globalThis.OPENDOC_COLLABORATION` (the seven methods the engine calls when a
// room is opened, shared or versioned) and it answers the identity question the
// link promised with `awaitIdentity=1`.
//
// Why identity is the first job, not an afterthought: the relay runs in
// `granted` mode, and under that policy a join is accepted only when the
// identity in the join equals the subject of the grant it presents
// (`server/src/access.rs`, `Access::Granted`). The engine's fallback identity
// is "You", which is nobody's subject, so a tab that joins before it knows who
// it is is refused `ODC-7003`. This script therefore starts the identity fetch
// as soon as it is parsed and hands it to the engine before the engine's
// bounded wait (`host_identity.mjs`, `IDENTITY_WAIT_MS`) runs out.
//
// The identity comes from the same authority the grant does: Frappe, over the
// share service's `/identity` endpoint, which asks `collab_access` with the
// visitor's own cookie. `name` is `full_name || user` there and in `grantFor`,
// so the two expressions cannot disagree.
//
// The file id is read off the room URL for every call, never baked in: this one
// file is served to every share link, and a placeholder would send every room's
// share to one file.
(function () {
  "use strict";

  var params = new URLSearchParams(window.location.search);
  var IDENTITY_POLL_MS = 50;
  var IDENTITY_POLL_LIMIT = 9000; // under the engine's 10 s wait, so a slow
                                  // engine still identity-checks before joining

  /** The Drive file id a room URL names, else this page's own `?room=`/`?file=`. */
  function roomIdFrom(room) {
    var source = typeof room === "string" && room ? room : params.get("room") || "";
    var match = /\/rooms\/([A-Za-z0-9_-]+)\/?$/.exec(source.split("?")[0]);
    if (match) return match[1];
    return params.get("file") || "";
  }

  function shareUrl(fileId, tail) {
    if (!fileId) throw new Error("This page is not attached to a shared document.");
    return "/collab/api/shares/" + encodeURIComponent(fileId) + tail;
  }

  function csrf() {
    return window.csrf_token || "";
  }

  async function failure(response, what) {
    var detail = "";
    try {
      var payload = await response.json();
      if (payload && payload.error) detail = ": " + payload.error;
    } catch (ignored) {
      // Not JSON. The status is the whole answer.
    }
    return new Error(what + " (" + response.status + ")" + detail);
  }

  window.OPENDOC_COLLABORATION = {
    async credentialsFor(payload) {
      var fileId = roomIdFrom(payload && payload.room);
      var response = await fetch("/collab/rooms/" + encodeURIComponent(fileId) + "/grant", {
        method: "POST",
        credentials: "include",
        headers: { "X-Frappe-CSRF-Token": csrf() },
      });
      if (!response.ok) throw await failure(response, "Collaboration grant was refused");
      return { grant: (await response.text()).trim() };
    },

    async createShare(payload) {
      var fileId = roomIdFrom();
      if (typeof window.OPENDOC_SHARE_FILE === "string" && window.OPENDOC_SHARE_FILE) {
        fileId = window.OPENDOC_SHARE_FILE;
      }
      // The room stores the collab snapshot, not the file, so the format this
      // document must be read and saved as travels WITH THE ROOM: `snapshot`
      // replays it as `X-Document-Format`, and that header is the only place the
      // engine looks. Without it every reader describes a `.docx` room as JSON
      // and its Save writes JSON into the `.docx`.
      var query = new URLSearchParams({ file: fileId });
      if (payload.format) query.set("format", payload.format);
      if (payload.name) query.set("name", payload.name);
      var response = await fetch("/collab/api/shares?" + query, {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/octet-stream",
          "X-Frappe-CSRF-Token": csrf(),
        },
        body: payload.bytes.slice(),
      });
      if (!response.ok) throw await failure(response, "Share creation was refused");
      return response.json();
    },

    async snapshotFor(payload) {
      var response = await fetch(shareUrl(roomIdFrom(payload && payload.room), "/snapshot"), {
        credentials: "include",
        headers: { Accept: "application/json" },
        cache: "no-store",
      });
      if (!response.ok) throw await failure(response, "Could not load the collaboration snapshot");
      var revision = Number(response.headers.get("X-Document-Revision"));
      var minimum = Number(payload && payload.minimumRevision);
      if (Number.isFinite(minimum) && (!Number.isFinite(revision) || revision < minimum)) {
        throw new Error("The shared checkpoint is behind; retry the join.");
      }
      return { bytes: new Uint8Array(await response.arrayBuffer()), revision: Number.isFinite(revision) ? revision : 0 };
    },

    async publishSnapshot(payload) {
      var response = await fetch(
        shareUrl(roomIdFrom(payload && payload.room), "/snapshot?revision=" + encodeURIComponent(String(payload.revision))),
        {
          method: "POST",
          credentials: "include",
          headers: {
            "Content-Type": "application/octet-stream",
            "X-Frappe-CSRF-Token": csrf(),
          },
          body: payload.bytes.slice(),
        },
      );
      if (!response.ok) throw await failure(response, "Could not publish the collaboration checkpoint");
    },

    async listVersions(payload) {
      var limit = Number(payload && payload.limit) || 25;
      var query = new URLSearchParams({ limit: String(limit) });
      if (payload && payload.before) query.set("before", payload.before);
      var response = await fetch(shareUrl(roomIdFrom(payload && payload.room), "/versions?" + query), {
        credentials: "include",
        cache: "no-store",
      });
      if (!response.ok) throw await failure(response, "Could not list collaboration versions");
      return response.json();
    },

    async saveVersion(payload) {
      var query = new URLSearchParams({ revision: String(payload.revision) });
      if (payload.name) query.set("name", payload.name);
      var response = await fetch(shareUrl(roomIdFrom(payload && payload.room), "/versions?" + query), {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/octet-stream",
          "X-Frappe-CSRF-Token": csrf(),
        },
        body: payload.bytes.slice(),
      });
      if (!response.ok) throw await failure(response, "Could not save a collaboration version");
      return response.json();
    },

    async versionBytes(payload) {
      var response = await fetch(
        shareUrl(roomIdFrom(payload && payload.room), "/versions/" + encodeURIComponent(payload.id)),
        { credentials: "include", cache: "no-store" },
      );
      if (!response.ok) throw await failure(response, "Could not load that version");
      var revision = Number(response.headers.get("X-Document-Revision"));
      return { bytes: new Uint8Array(await response.arrayBuffer()), revision: Number.isFinite(revision) ? revision : 0 };
    },
  };

  // ---- Who is joining -------------------------------------------------------
  //
  // Started immediately, resolved before the engine opens the room. A failure
  // here is NOT fatal and is not retried: the link still opens, and the engine's
  // own bounded wait runs out and joins as "You", which the relay refuses with
  // the sentence that already exists for it. Saying nothing is worse than that
  // only in the console, so one warning goes there.
  if (params.get("awaitIdentity") !== "1") return;
  var fileId = roomIdFrom();
  if (!fileId) return;

  function identifyWhenReady(who, startedAt) {
    var api = window.opendoc;
    if (api && typeof api.identify === "function") {
      api.identify({ id: who.id, name: who.name });
      return;
    }
    if (Date.now() - startedAt > IDENTITY_POLL_LIMIT) {
      console.warn("opendoc: the editor was not ready for the identity in time; the join will run unidentified.");
      return;
    }
    window.setTimeout(function () {
      identifyWhenReady(who, startedAt);
    }, IDENTITY_POLL_MS);
  }

  fetch(shareUrl(fileId, "/identity"), {
    credentials: "include",
    cache: "no-store",
    headers: { Accept: "application/json" },
  })
    .then(function (response) {
      return response.ok ? response.json() : null;
    })
    .then(function (who) {
      if (!who || !who.id || !who.name) return;
      identifyWhenReady(who, Date.now());
    })
    .catch(function (error) {
      console.warn("opendoc: could not establish who is opening this share link", error);
    });
})();
