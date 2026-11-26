"use strict";

(function () {
  var status = $("game-studio-status");
  var loading = $("game-studio-loading");
  var frame = $("game-studio-frame");
  var view = $("game-studio-view");
  var deadline = 0;

  function showError(message) {
    status.textContent = message;
    loading.textContent = message;
    frame.classList.add("hidden");
  }

  function waitUntilReady() {
    api("GET", "/api/game-studio").then(function (result) {
      if (result.ready) {
        status.textContent = "Ready";
        loading.classList.add("hidden");
        frame.classList.remove("hidden");
        if (frame.src !== result.url + "/") frame.src = result.url + "/";
        return;
      }
      if (result.error) {
        showError(result.error);
        return;
      }
      if (Date.now() >= deadline) {
        showError("Game Studio is taking too long to start. Check the Comet Game Studio log.");
        return;
      }
      status.textContent = "Starting Game Studio…";
      loading.textContent = "Starting Game Studio…";
      setTimeout(waitUntilReady, 1200);
    }).catch(function (error) {
      showError("Could not start Game Studio: " + error.message);
    });
  }

  function openGameStudio() {
    view.classList.remove("hidden");
    loading.classList.remove("hidden");
    status.textContent = "Starting Game Studio…";
    deadline = Date.now() + 300000;
    api("POST", "/api/game-studio/start", {}).then(function (result) {
      if (result.ready) {
        status.textContent = "Ready";
        loading.classList.add("hidden");
        frame.classList.remove("hidden");
        if (frame.src !== result.url + "/") frame.src = result.url + "/";
        return;
      }
      if (result.error) {
        showError(result.error);
        return;
      }
      waitUntilReady();
    }).catch(function (error) {
      showError(error.message);
    });
  }

  function closeGameStudio() {
    view.classList.add("hidden");
  }

  $("game-studio-btn").onclick = openGameStudio;
  $("game-studio-close").onclick = closeGameStudio;
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !view.classList.contains("hidden")) closeGameStudio();
  });
})();
