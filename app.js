const API_BASE = "http://localhost:8000"; // Replace with your deployed API URL when hosting.
const input = document.getElementById("videoInput");
const browseBtn = document.getElementById("browseBtn");
const dropzone = document.getElementById("dropzone");
const createBtn = document.getElementById("createBtn");
const selectedFile = document.getElementById("selectedFile");
const fileName = document.getElementById("fileName");
const fileSize = document.getElementById("fileSize");
let chosenFile = null;
let pollTimer = null;

browseBtn.addEventListener("click", () => input.click());
dropzone.addEventListener("click", e => { if (!e.target.closest("button")) input.click(); });
input.addEventListener("change", () => setFile(input.files[0]));
["dragenter","dragover"].forEach(evt => dropzone.addEventListener(evt, e => {e.preventDefault();dropzone.classList.add("dragover")}));
["dragleave","drop"].forEach(evt => dropzone.addEventListener(evt, e => {e.preventDefault();dropzone.classList.remove("dragover")}));
dropzone.addEventListener("drop", e => setFile(e.dataTransfer.files[0]));
document.getElementById("removeFile").addEventListener("click", clearFile);

function setFile(file) {
  if (!file) return;
  const allowed = /\.(mp4|mov|m4v|webm|mkv)$/i.test(file.name);
  if (!allowed) { alert("Please choose an MP4, MOV, M4V, WEBM or MKV video."); return; }
  if (file.size > 2 * 1024 * 1024 * 1024) { alert("This MVP currently supports uploads up to 2 GB."); return; }
  chosenFile = file;
  fileName.textContent = file.name;
  fileSize.textContent = `${(file.size / 1024 / 1024).toFixed(1)} MB`;
  selectedFile.hidden = false;
  createBtn.disabled = false;
}
function clearFile() {
  chosenFile = null; input.value = ""; selectedFile.hidden = true; createBtn.disabled = true;
}
function setProgress(status, message, pct) {
  document.getElementById("progressCard").hidden = false;
  document.getElementById("progressStatus").textContent = status;
  document.getElementById("progressTitle").textContent = status === "completed" ? "Your clips are ready" : "CLIPVANTA is working";
  document.getElementById("progressMessage").textContent = message;
  document.getElementById("progressFill").style.width = `${pct}%`;
}
createBtn.addEventListener("click", async () => {
  if (!chosenFile) return;
  createBtn.disabled = true;
  createBtn.textContent = "Uploading video…";
  setProgress("Uploading", "Sending your video to the processing server.", 8);
  try {
    const form = new FormData(); form.append("video", chosenFile);
    const response = await fetch(`${API_BASE}/api/jobs`, {method:"POST", body:form});
    if (!response.ok) throw new Error(await response.text());
    const data = await response.json();
    setProgress("Queued", "Your video has been uploaded. Transcription will begin shortly.", 12);
    pollTimer = setInterval(() => pollJob(data.job_id), 4000);
    pollJob(data.job_id);
  } catch (err) {
    setProgress("Error", friendlyError(err), 0);
    createBtn.disabled = false; createBtn.innerHTML = '<span>✦</span> Generate my clips <span class="arrow">→</span>';
  }
});
async function pollJob(id) {
  try {
    const response = await fetch(`${API_BASE}/api/jobs/${id}`);
    if (!response.ok) throw new Error(await response.text());
    const job = await response.json();
    const states = {
      queued:[15,"Your video is in the queue."],
      transcribing:[40,"AI is listening to the video and identifying moments."],
      rendering:[75,"The selected moments are being rendered as vertical clips."],
      completed:[100,"Your clips have been generated. Preview and download them below."],
      failed:[0,job.error || "The processing failed."]
    };
    const [pct,msg] = states[job.status] || [20,"Processing your video…"];
    setProgress(job.status.charAt(0).toUpperCase()+job.status.slice(1), msg, pct);
    if (job.status === "completed") {
      clearInterval(pollTimer); showClips(job.clips || []);
      createBtn.disabled = false; createBtn.innerHTML = '<span>✦</span> Generate my clips <span class="arrow">→</span>';
    } else if (job.status === "failed") {
      clearInterval(pollTimer); createBtn.disabled = false;
      createBtn.innerHTML = '<span>✦</span> Try again <span class="arrow">→</span>';
    }
  } catch (err) {
    clearInterval(pollTimer); setProgress("Connection error", friendlyError(err), 0);
    createBtn.disabled = false; createBtn.innerHTML = '<span>✦</span> Try again <span class="arrow">→</span>';
  }
}
function showClips(clips) {
  const grid = document.getElementById("clipGrid"); grid.innerHTML = "";
  document.getElementById("resultCount").textContent = `${clips.length} clips generated from your video.`;
  clips.forEach(clip => {
    const card = document.createElement("article"); card.className = "clip-card";
    const preview = document.createElement("div"); preview.className = "clip-preview"; preview.textContent = "▶";
    const info = document.createElement("div"); info.className = "clip-info";
    const title = document.createElement("b"); title.textContent = `${clip.title} · ${clip.duration}s`;
    const desc = document.createElement("p"); desc.textContent = clip.transcript || "Your selected video moment.";
    const link = document.createElement("a"); link.href = `${API_BASE}${clip.download_url}`; link.textContent = "Download clip ↓"; link.download = `${clip.id}.mp4`;
    info.append(title, desc, link); card.append(preview, info); grid.append(card);
  });
  document.getElementById("results").hidden = false;
}
function friendlyError(err) {
  const msg = String(err.message || err);
  if (msg.includes("Failed to fetch")) return "Can't connect to the CLIPVANTA API. Make sure the backend is running and API_BASE is correct.";
  return msg.replace(/^Error:\s*/,"").slice(0,500);
}
