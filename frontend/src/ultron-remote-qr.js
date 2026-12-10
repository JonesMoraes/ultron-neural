import qrcode from "./vendor/qrcode-generator.mjs";

export function inviteQrDataURL(link) {
  const url = new URL(link);
  const allowedHost = url.hostname.endsWith(".trycloudflare.com") || url.hostname.endsWith(".ts.net");
  if (url.protocol !== "https:" || !allowedHost || url.port ||
      url.pathname !== "/remote/pair" || url.username || url.password || url.search ||
      !/^[A-Za-z0-9_-]{43}$/.test(url.hash.slice(1))) {
    throw new Error("Convite privado inválido.");
  }
  const qr = qrcode(0, "M");
  qr.addData(url.href);
  qr.make();
  return qr.createDataURL(5, 20);
}

