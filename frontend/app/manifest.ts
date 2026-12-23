import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Liner Notes",
    short_name: "Liner Notes",
    description:
      "Catalog, search, and enrich your physical Music CD collection with AI-powered insights",
    start_url: "/",
    display: "standalone",
    background_color: "#F3F1EC",
    theme_color: "#F3F1EC",
    icons: [
      {
        src: "/icon-192.png",
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: "/icon-512.png",
        sizes: "512x512",
        type: "image/png",
      },
    ],
  };
}
