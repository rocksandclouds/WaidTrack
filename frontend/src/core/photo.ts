import { toPosition } from "./geo";
import type { Position } from "./types";

/** Foto für den Server: verkleinertes JPEG. Ort und Zeit kommen aus dem Original und gehen nur als Angaben zum Stück mit. */
export interface PreparedPhoto {
  image: Blob;
  /** Objekt-URL für die Vorschau; mit releasePhoto freigeben */
  url: string;
  position: Position | null;
  taken: { day: string; time: string } | null;
}

const TARGET = 2_100_000;
/** längste Seite und Qualität, der Reihe nach, bis die Zielgröße passt */
const STEPS: [number, number][] = [[4032, 0.85], [4032, 0.75], [3200, 0.8], [2560, 0.8], [2048, 0.75]];

/** Größe auf eine längste Seite von `max` verkleinern (nie vergrößern) */
export const fitSize = (w: number, h: number, max: number): [number, number] => {
  const f = Math.min(1, max / Math.max(w, h));
  return [Math.max(1, Math.round(w * f)), Math.max(1, Math.round(h * f))];
};

/** „2026:05:03 20:45:12“ (Ortszeit der Kamera) */
export const exifTime = (value: unknown): PreparedPhoto["taken"] => {
  const m = /^(\d{4}):(\d{2}):(\d{2}) (\d{2}:\d{2})/.exec(typeof value === "string" ? value : "");
  return m && m[1] !== "0000" ? { day: `${m[1]}-${m[2]}-${m[3]}`, time: m[4] } : null;
};

const readExif = async (file: File): Promise<Pick<PreparedPhoto, "position" | "taken">> => {
  try {
    const { gps, parse } = await import("exifr");
    const [place, tags] = await Promise.all([
      gps(file).catch(() => null),
      parse(file, { pick: ["DateTimeOriginal"], reviveValues: false }).catch(() => null) as Promise<{ DateTimeOriginal?: unknown } | null>,
    ]);
    return { position: place ? toPosition(place.latitude, place.longitude) : null, taken: exifTime(tags?.DateTimeOriginal) };
  } catch {
    return { position: null, taken: null };
  }
};

const toJpeg = async (img: HTMLImageElement, max: number, quality: number): Promise<Blob> => {
  const [w, h] = fitSize(img.naturalWidth, img.naturalHeight, max);
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  const blob = ctx && (await new Promise<Blob | null>((done) => {
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, w, h);
    ctx.drawImage(img, 0, 0, w, h);
    canvas.toBlob(done, "image/jpeg", quality);
  }));
  // Speicher sofort freigeben, sonst wird es bei mehreren Fotos am Handy eng
  canvas.width = canvas.height = 0;
  if (!blob) throw new Error("Das Foto kann nicht verkleinert werden");
  return blob;
};

export const preparePhoto = async (file: File): Promise<PreparedPhoto> => {
  const source = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = source;
    try {
      await img.decode();
    } catch {
      throw new Error(`„${file.name}“ kann dieser Browser nicht als Foto öffnen`);
    }
    let image: Blob | undefined;
    for (const [size, quality] of STEPS) {
      image = await toJpeg(img, size, quality);
      if (image.size <= TARGET) break;
    }
    return { image: image!, url: URL.createObjectURL(image!), ...(await readExif(file)) };
  } finally {
    URL.revokeObjectURL(source);
  }
};

export const releasePhoto = (photo: PreparedPhoto): void => URL.revokeObjectURL(photo.url);
