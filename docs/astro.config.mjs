import starlight from "@astrojs/starlight";
import { defineConfig, fontProviders } from "astro/config";

const repo = "https://github.com/suggestionsbot/stoat";

export default defineConfig({
  site: "https://stoat.suggestions.gg",
  fonts: [
    {
      // Downloaded when the site is built, so visitors never contact a font service
      provider: fontProviders.fontsource(),
      name: "Barlow",
      cssVariable: "--font-barlow",
      weights: [600, 700],
      styles: ["normal"],
      subsets: ["latin"],
    },
  ],
  integrations: [
    starlight({
      title: "Suggestions for Stoat",
      description: "A bot that lets your Stoat server suggest ideas and vote on them.",
      logo: { src: "./src/assets/logo.png", alt: "" },
      favicon: "/favicon.png",
      customCss: ["./src/styles/theme.css"],
      expressiveCode: { defaultProps: { frame: "none", wrap: true } },
      components: {
        Footer: "./src/components/Footer.astro",
        Head: "./src/components/Head.astro",
        Hero: "./src/components/Hero.astro",
        SocialIcons: "./src/components/SocialIcons.astro",
      },
      editLink: { baseUrl: `${repo}/edit/main/docs/` },
      social: [{ icon: "github", label: "GitHub", href: repo }],
      sidebar: [
        {
          label: "Using the bot",
          items: [
            "guides/setup",
            "guides/suggesting",
            "guides/staff",
            "guides/commands",
            "guides/problems",
          ],
        },
        { label: "Hosting it yourself", items: ["hosting/install", "hosting/settings"] },
        { label: "About", items: ["support", "data", "privacy", "terms"] },
      ],
    }),
  ],
});
