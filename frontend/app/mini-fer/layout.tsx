import type { Metadata } from "next";

// La pestaña dice de quién es (la página es solo el chat de Mini Fer: app/mini-fer/page.tsx).
export const metadata: Metadata = { title: "Mini Fer · Core Tienda" };

export default function LayoutMiniFer({ children }: { children: React.ReactNode }) {
  return children;
}
