export interface ImagePrepOptions {
  rotateDeg?: number;
  contrastBoost?: boolean;
  cropMarginPct?: number;
  maxDim?: number;
}

export interface PreparedImage {
  blob: Blob;
  previewUrl: string;
  width: number;
  height: number;
  blurScore: number;
  meanLuma: number;
  isBlurryOrDark: boolean;
}

export async function prepareScanImage(
  file: Blob,
  opts: ImagePrepOptions = {}
): Promise<PreparedImage> {
  const { rotateDeg = 0, contrastBoost = true, cropMarginPct = 0, maxDim = 2000 } = opts;
  const bitmap = await createImageBitmap(file);
  const rot = ((rotateDeg % 360) + 360) % 360;
  const swap = rot === 90 || rot === 270;

  const trimX = Math.floor((bitmap.width * cropMarginPct) / 200);
  const trimY = Math.floor((bitmap.height * cropMarginPct) / 200);
  const srcW = Math.max(bitmap.width - trimX * 2, 32);
  const srcH = Math.max(bitmap.height - trimY * 2, 32);

  let outW = swap ? srcH : srcW;
  let outH = swap ? srcW : srcH;
  const scale = Math.min(1, maxDim / Math.max(outW, outH));
  outW = Math.max(1, Math.round(outW * scale));
  outH = Math.max(1, Math.round(outH * scale));

  const canvas = document.createElement("canvas");
  canvas.width = outW;
  canvas.height = outH;
  const ctx = canvas.getContext("2d")!;
  ctx.save();
  ctx.translate(outW / 2, outH / 2);
  ctx.rotate((rot * Math.PI) / 180);
  const drawW = swap ? outH : outW;
  const drawH = swap ? outW : outH;
  ctx.drawImage(bitmap, trimX, trimY, srcW, srcH, -drawW / 2, -drawH / 2, drawW, drawH);
  ctx.restore();
  bitmap.close?.();

  // Compute Laplacian variance on downsampled analysis grid & optionally boost contrast
  const imgData = ctx.getImageData(0, 0, outW, outH);
  const d = imgData.data;
  if (contrastBoost) {
    const factor = 1.2;
    for (let i = 0; i < d.length; i += 4) {
      d[i] = Math.min(255, Math.max(0, (d[i] - 128) * factor + 128));
      d[i + 1] = Math.min(255, Math.max(0, (d[i + 1] - 128) * factor + 128));
      d[i + 2] = Math.min(255, Math.max(0, (d[i + 2] - 128) * factor + 128));
    }
    ctx.putImageData(imgData, 0, 0);
  }

  // Blur & brightness check on center crop stride
  let lumaSum = 0;
  let lumaCount = 0;
  let lapSum = 0;
  let lapSqSum = 0;
  const stride = Math.max(1, Math.floor(Math.min(outW, outH) / 120));
  const lumaAt = (x: number, y: number) => {
    const idx = (y * outW + x) * 4;
    return 0.299 * d[idx] + 0.587 * d[idx + 1] + 0.114 * d[idx + 2];
  };
  for (let y = stride; y < outH - stride; y += stride) {
    for (let x = stride; x < outW - stride; x += stride) {
      const c = lumaAt(x, y);
      lumaSum += c;
      lumaCount += 1;
      const lap =
        lumaAt(x - stride, y) +
        lumaAt(x + stride, y) +
        lumaAt(x, y - stride) +
        lumaAt(x, y + stride) -
        4 * c;
      lapSum += lap;
      lapSqSum += lap * lap;
    }
  }
  const meanLuma = lumaCount ? lumaSum / lumaCount : 128;
  const lapMean = lumaCount ? lapSum / lumaCount : 0;
  const blurScore = lumaCount ? Math.max(0, lapSqSum / lumaCount - lapMean * lapMean) : 100;
  const isBlurryOrDark = blurScore < 35 || meanLuma < 45;

  const blob = await new Promise<Blob>((resolve) =>
    canvas.toBlob((b) => resolve(b || file), "image/png", 0.92)
  );
  return {
    blob,
    previewUrl: URL.createObjectURL(blob),
    width: outW,
    height: outH,
    blurScore: Math.round(blurScore),
    meanLuma: Math.round(meanLuma),
    isBlurryOrDark
  };
}
