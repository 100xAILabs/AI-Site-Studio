import { API_BASE } from "@/lib/apiBase";

const BACKEND_ORIGIN = API_BASE.replace(/\/api\/v1\/?$/, "");

export function resolveImageSrc(src) {
  if (!src || typeof src !== "string") return "";
  const trimmed = src.trim();
  if (!trimmed) return "";
  if (trimmed.startsWith("/api/")) {
    return `${BACKEND_ORIGIN}${trimmed}`;
  }
  return trimmed;
}

export default function Image({ src, alt, width, height, className, fill, ...props }) {
  const style = fill
    ? { position: 'absolute', height: '100%', width: '100%', left: 0, top: 0, right: 0, bottom: 0, color: 'transparent', objectFit: 'cover', maxWidth: '100%', maxHeight: '100%' }
    : {};
  const resolvedSrc = resolveImageSrc(src);
  return <img src={resolvedSrc || undefined} alt={alt || ''} width={width} height={height} className={className} style={{ ...style, ...(props.style || {}) }} {...props} />;
}
