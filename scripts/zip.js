// Build a local, uncompressed ZIP with UTF-8 names. No network or libraries.
function makeZip(files) {
  const encoder = new TextEncoder(), local = [], central = [];
  let offset = 0;
  function u16(v, n) { v.push(n & 255, (n >>> 8) & 255); }
  function u32(v, n) { u16(v, n & 65535); u16(v, (n >>> 16) & 65535); }
  function crc32(bytes) {
    let crc = 0xffffffff;
    for (const byte of bytes) { crc ^= byte; for (let i=0;i<8;i++) crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1)); }
    return (crc ^ 0xffffffff) >>> 0;
  }
  for (const [name, text] of Object.entries(files)) {
    const filename = encoder.encode(name), data = encoder.encode(text), crc = crc32(data), header = [];
    u32(header,0x04034b50);u16(header,20);u16(header,0x0800);u16(header,0);u16(header,0);u16(header,0x21);
    u32(header,crc);u32(header,data.length);u32(header,data.length);u16(header,filename.length);u16(header,0);
    local.push(new Uint8Array(header), filename, data);
    const entry=[];u32(entry,0x02014b50);u16(entry,20);u16(entry,20);u16(entry,0x0800);u16(entry,0);u16(entry,0);u16(entry,0x21);
    u32(entry,crc);u32(entry,data.length);u32(entry,data.length);u16(entry,filename.length);u16(entry,0);u16(entry,0);u16(entry,0);u16(entry,0);u32(entry,0);u32(entry,offset);
    central.push(new Uint8Array(entry),filename);offset += header.length+filename.length+data.length;
  }
  const centralSize=central.reduce((n,p)=>n+p.length,0),end=[];
  u32(end,0x06054b50);u16(end,0);u16(end,0);u16(end,Object.keys(files).length);u16(end,Object.keys(files).length);u32(end,centralSize);u32(end,offset);u16(end,0);
  return new Blob([...local,...central,new Uint8Array(end)],{type:'application/zip'});
}
