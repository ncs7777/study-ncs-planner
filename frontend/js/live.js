async function connectLive(path, { onUpdate, onRevoked, onState }) {
  while (true) {
    try {
      const res = await fetch(path, { headers: { Authorization: `Bearer ${getToken()}` } });
      if (res.status === 401) return goLogin();
      if (res.status === 404) return onRevoked();
      if (!res.ok) throw new Error(res.status);
      onState(true);
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += value;
        const parts = buffer.split("\n\n");  
        buffer = parts.pop();                
        for (const part of parts) {
          const event = part.match(/^event: (.+)$/m)?.[1];
          const data = part.match(/^data: (.+)$/m)?.[1];
          if (event === "revoked") return onRevoked();
          if (event === "update") onUpdate(JSON.parse(data));
        }
      }
    } catch {  }
    onState(false);
    await new Promise((r) => setTimeout(r, 2000));
  }
}
