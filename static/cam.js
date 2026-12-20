async function startCam(video) {
  try {
    video.srcObject = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 } });
    await video.play();
    return true;
  } catch (e) { return false; }
}
function snap(video) {
  const c = document.createElement('canvas'); c.width = 480; c.height = 360;
  c.getContext('2d').drawImage(video, 0, 0, 480, 360);
  return c.toDataURL('image/jpeg', 0.85);
}
async function post(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  return r.json();
}
