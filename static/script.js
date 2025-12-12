// static/script.js
document.addEventListener("DOMContentLoaded", () => {
  const markBtn = document.getElementById("markBtn");
  const regForm = document.getElementById("regForm");
  const exportBtn = document.getElementById("exportBtn");
  const balloons = document.getElementById("balloons");
  const remainingEl = document.getElementById("remaining");

  if (markBtn) {
    markBtn.addEventListener("click", async () => {
      // check status
      let resp = await fetch("/status");
      let js = await resp.json();
      if (!js.active_hour) {
        toast("Attendance not open now.");
        speak("Attendance not open now");
        return;
      }
      toast("Starting face scanner. Look at camera...");
      // call mark endpoint
      let r = await fetch("/mark_attendance", {method:"POST"});
      let d = await r.json();
      if (d.status === "marked") {
        toast("Attendance Marked ✅");
        celebrate()
        speak("Attendance marked successfully")
      } else if (d.status === "already") {
        toast("Already marked for this hour");
        speak("You have already been marked")
      } else if (d.status === "not_recognized" || d.status === "no_face") {
        toast("Face not recognized. Please contact admin.");
        speak("Let's try next time");
      } else {
        toast(d.message || "Unknown result");
      }
    });
  }

  if (regForm) {
    regForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      let form = new FormData(regForm);
      toast("Capturing face images - look at camera");
      let resp = await fetch("/register_face", {method:"POST", body:form});
      let data = await resp.json();
      if (data.status === "ok") {
        toast(`Captured ${data.captured} images. Model retrained.`);
        speak("Face registered successfully");
      } else {
        toast(data.message || "Error during registration");
        speak("Registration failed");
      }
    });
  }

  if (exportBtn) {
    exportBtn.addEventListener("click", async () => {
      let date = document.getElementById("exportDate").value;
      let url = "/export_csv";
      if (date) url += "?date="+date;
      window.location = url;
    });
  }

  function toast(msg){
    const el = document.createElement("div");
    el.className = "toast";
    el.innerText = msg;
    document.body.appendChild(el);
    setTimeout(()=>el.remove(), 4000);
  }

  function speak(text){
    // try browser TTS
    try{
      const ut = new SpeechSynthesisUtterance(text);
      window.speechSynthesis.speak(ut);
    }catch(e){
      // fallback: do nothing (server TTS also runs)
      console.warn("TTS failed", e)
    }
  }

  function celebrate(){
    balloons.style.display = "block";
    for(let i=0;i<10;i++){
      const b = document.createElement("div");
      b.className = "balloon";
      b.style.left = (10 + Math.random()*80) + "%";
      b.style.background = `hsl(${Math.random()*360} 70% 60%)`;
      b.style.width = (20 + Math.random()*40) + "px";
      b.style.height = (30 + Math.random()*60) + "px";
      b.style.animationDuration = (3 + Math.random()*3) + "s";
      balloons.appendChild(b);
      setTimeout(()=> b.remove(), 5000);
    }
    setTimeout(()=> balloons.style.display = "none", 5500);
  }

  // poll for remaining time
  setInterval(async ()=>{
    let resp = await fetch("/status");
    let js = await resp.json();
    if (remainingEl) remainingEl.innerText = js.remaining_seconds || 0;
  }, 3000);

});
