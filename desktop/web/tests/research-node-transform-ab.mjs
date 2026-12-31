// Research only; never modify production src or install an alternate Kit.
// Build once, then use the same marked bundle for alternating independent runs:
// STUDIO_RESEARCH_BUILD=1 STUDIO_RESEARCH_DIST=/tmp/studio-node-transform-ab-1 node tests/research-node-transform-ab.mjs
// STUDIO_RESEARCH_DIST=/tmp/studio-node-transform-ab-1 STUDIO_RESEARCH_CASE=with-kit-position STUDIO_RESEARCH_GESTURE=single STUDIO_BROWSER_EXECUTABLE=/tmp/chromium node tests/research-node-transform-ab.mjs
// Alternate with without-kit-position; repeat 3+3 for single and cross group.
// Optional STUDIO_RESEARCH_THEME=liquid-dark|daiqing-dark|heritage,
// STUDIO_RESEARCH_DPR=1|2 and STUDIO_RESEARCH_SCREENSHOTS=/tmp/studio-node-transform-pixels.
process.env.STUDIO_RESEARCH_EXPERIMENT='node-transform'
await import('./research-groups-render-ab.mjs')
