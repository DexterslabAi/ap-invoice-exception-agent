/* Lighthouse CI: serves docs/ locally and fails the build if a score drops below the floor. */
module.exports = {
  ci: {
    collect: {
      staticDistDir: "./docs",
      url: ["http://localhost/index.html"],
      numberOfRuns: 3,
      settings: { preset: "desktop", chromeFlags: "--no-sandbox --headless=new" },
    },
    assert: {
      assertions: {
        "categories:accessibility": ["error", { minScore: 1 }],
        "categories:best-practices": ["error", { minScore: 0.95 }],
        "categories:seo": ["error", { minScore: 0.9 }],
        "categories:performance": ["error", { minScore: 0.6, aggregationMethod: "median-run" }],
      },
    },
    upload: { target: "filesystem", outputDir: ".lighthouseci" },
  },
};
