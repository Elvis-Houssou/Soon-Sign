const MAX_SIDE = 2000;

/** Phone photo → JPEG with the longest side ≤ 2000 px (never upscaled), optionally black and white. */
export async function prepareImage(file: File, opts: { bw: boolean }): Promise<Blob> {
  const bmp = await createImageBitmap(file); // honours EXIF orientation
  const scale = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height));
  const w = Math.round(bmp.width * scale), h = Math.round(bmp.height * scale);
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d")!;
  if (opts.bw) ctx.filter = "grayscale(1) contrast(1.35) brightness(1.08)";
  ctx.drawImage(bmp, 0, 0, w, h);
  bmp.close();
  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("Image illisible"))), "image/jpeg", 0.85));
}
