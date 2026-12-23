const byId = (id) => document.getElementById(id);
const readButton = byId("read");
const statusLine = byId("status");
const result = byId("result");

// Older iPhones refuse a canvas with more pixels than this.
const MAX_PIXELS = 16_777_216;
const LOADING = "Getting the reader ready. The first visit downloads about 20 MB.";

const photos = {}; // side: the photo as the reader takes it, a JPEG or PNG file
const shown = []; // object URLs of the result on screen, freed when it goes
let worker = null;
let ready = false;
let run = 0; // a result for an earlier run is dropped: the photos have changed since
let reading = false;

function startWorker() {
  ready = false;
  worker = new Worker("worker.js", { type: "module" });
  worker.onmessage = ({ data }) => {
    if (data.type === "ready") {
      ready = true;
      say(reading ? "Reading the photos." : "Ready.");
    } else if (data.type === "failed") {
      fail(data.stage, data.detail);
    } else if (data.run === run) {
      finish(data);
    }
  };
  worker.onerror = (event) => fail(ready ? "read" : "load", event.message);
}

function fail(stage, detail) {
  console.error(detail);
  worker?.terminate();
  worker = null;
  reading = false;
  say(
    stage === "load"
      ? "The reader did not load. Check your connection, then press Check print area again."
      : "The reader stopped on these photos. Try again, or take them again from straight above.",
  );
  update();
}

function say(text) {
  statusLine.textContent = text;
  statusLine.classList.toggle("busy", reading || (worker !== null && !ready));
}

function update() {
  readButton.disabled = !photos.front || reading;
  byId("flip-field").hidden = !photos.back;
}

function clearResult() {
  run += 1;
  reading = false;
  result.hidden = true;
  shown.splice(0).forEach((url) => URL.revokeObjectURL(url));
  if (ready) say("Ready.");
  update();
}

function show(blob) {
  const url = URL.createObjectURL(blob);
  shown.push(url);
  return url;
}

// The reader takes JPEG and PNG; anything else the browser can open, such as an iPhone's HEIC, is redrawn.
async function asReadable(file, image) {
  const pixels = image.naturalWidth * image.naturalHeight;
  if (["image/jpeg", "image/png"].includes(file.type) && pixels <= MAX_PIXELS) return file;
  const shrink = Math.min(1, Math.sqrt(MAX_PIXELS / pixels));
  const canvas = document.createElement("canvas");
  canvas.width = Math.floor(image.naturalWidth * shrink);
  canvas.height = Math.floor(image.naturalHeight * shrink);
  canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
  const blob = await new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.95));
  if (!blob) throw new Error("the browser could not redraw the photo");
  return blob;
}

function setUpSide(box) {
  const side = box.dataset.side;
  const frame = box.querySelector(".frame");
  const image = box.querySelector("img");
  const remove = box.querySelector(".remove");
  const fault = box.querySelector(".fault");

  function clear() {
    delete photos[side];
    URL.revokeObjectURL(image.src);
    image.removeAttribute("src");
    frame.hidden = remove.hidden = true;
    clearResult();
  }

  async function take(file) {
    clear();
    fault.textContent = "";
    image.src = URL.createObjectURL(file);
    try {
      await image.decode();
      photos[side] = await asReadable(file, image);
      frame.hidden = remove.hidden = false;
    } catch (error) {
      console.error(error);
      clear();
      fault.textContent = "This browser cannot open that file as a photo.";
    }
    update();
  }

  for (const input of box.querySelectorAll("input")) {
    input.addEventListener("change", () => {
      const [file] = input.files;
      input.value = ""; // so choosing the same file again still counts as a change
      if (file) take(file);
    });
  }
  remove.addEventListener("click", clear);
}

byId("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (readButton.disabled) return;
  clearResult();
  const mine = run;
  reading = true;
  update();
  if (!worker) startWorker();
  say(ready ? "Reading the photos." : LOADING);
  const front = await photos.front.arrayBuffer();
  const back = photos.back && (await photos.back.arrayBuffer());
  if (mine !== run) return;
  worker?.postMessage(
    { run, front, back, piece: byId("piece").value, flip: byId("flip").value },
    back ? [front, back] : [front],
  );
});

function finish({ summary, overlays }) {
  reading = false;
  say("");
  update();
  byId("result-title").textContent = summary.complete ? "Your print area" : "Not enough could be read";
  const found = summary.found ?? {};
  byId("found").textContent = ["front", "back"]
    .filter((side) => typeof found[side] === "number")
    .map((side) => `${side === "front" ? "Front" : "Back"}: ${found[side]} ${found[side] === 1 ? "piece" : "pieces"} read.`)
    .join(" ");
  byId("problems").replaceChildren(
    ...summary.problems.map((text) => Object.assign(document.createElement("li"), { textContent: text })),
  );
  byId("facts").replaceChildren(
    ...(summary.facts ?? []).flatMap(([name, value]) => [
      Object.assign(document.createElement("dt"), { textContent: name }),
      Object.assign(document.createElement("dd"), { textContent: value }),
    ]),
  );
  byId("overlays").replaceChildren(
    ...Object.entries(overlays).map(([side, bytes]) => {
      const link = document.createElement("a");
      link.href = show(new Blob([bytes], { type: "image/jpeg" }));
      link.target = "_blank";
      const picture = document.createElement("img");
      picture.src = link.href;
      picture.alt = `Your photo of the ${side}, with the edges of each piece that was read outlined in green`;
      link.append(picture);
      const figure = document.createElement("figure");
      const caption = document.createElement("figcaption");
      caption.textContent = `${side === "front" ? "Front" : "Back"}: ${
        found[side] ? "green lines are the edges it found" : "no piece was read here"
      }.`;
      figure.append(link, caption);
      return figure;
    }),
  );
  const save = byId("profile");
  save.hidden = !summary.complete;
  if (summary.complete) {
    save.href = show(new Blob([JSON.stringify(summary.profile, null, 2) + "\n"], { type: "application/json" }));
  }
  result.hidden = false;
  result.focus({ preventScroll: true });
  result.scrollIntoView({ block: "start" });
}

// Only a touch device opens a camera from the capture button; a computer shows its file list instead.
// Either sign of touch keeps the button: a phone taken for a computer would lose its camera.
const touch = navigator.maxTouchPoints > 0 || matchMedia("(any-pointer: coarse)").matches;
document.body.classList.toggle("no-touch", !touch);

document.querySelectorAll(".side").forEach(setUpSide);
byId("piece").addEventListener("change", clearResult);
byId("flip").addEventListener("change", clearResult);
startWorker();
say(LOADING);
update();
