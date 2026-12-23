// Runs the cutsheet package under Pyodide, off the page's own thread so the page stays responsive.
import { loadPyodide } from "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs";

async function start() {
  const [pyodide, source] = await Promise.all([
    loadPyodide({ packages: ["numpy", "opencv-python"] }),
    fetch("cutsheet.zip").then((reply) => {
      if (!reply.ok) throw new Error(`cutsheet.zip: ${reply.status}`);
      return reply.arrayBuffer();
    }),
  ]);
  pyodide.unpackArchive(source, "zip");
  return { pyodide, web: pyodide.pyimport("cutsheet.web") };
}

const loading = start();
loading.then(
  () => postMessage({ type: "ready" }),
  (error) => postMessage({ type: "failed", stage: "load", detail: String(error) }),
);

onmessage = async ({ data }) => {
  const { pyodide, web } = await loading;
  try {
    const front = pyodide.toPy(new Uint8Array(data.front));
    // undefined becomes None in Python; null does not.
    const back = data.back ? pyodide.toPy(new Uint8Array(data.back)) : undefined;
    const reading = web.read_upload(front, back, data.piece, data.flip);
    const overlays = reading.overlays.toJs({ dict_converter: Object.fromEntries });
    postMessage({ type: "read", run: data.run, summary: JSON.parse(reading.summary), overlays });
    for (const proxy of [front, back, reading]) proxy?.destroy();
  } catch (error) {
    postMessage({ type: "failed", stage: "read", detail: String(error) });
  }
};
