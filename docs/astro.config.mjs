import starlight from "@astrojs/starlight";
import { defineConfig } from "astro/config";

export default defineConfig({
  site: "https://stoat.suggestions.gg",
  integrations: [
    starlight({
      title: "Suggestions for Stoat",
      social: [
        {
          icon: "github",
          label: "GitHub",
          href: "https://github.com/suggestionsbot/stoat",
        },
      ],
    }),
  ],
});
