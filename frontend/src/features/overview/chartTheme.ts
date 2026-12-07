/*
 * Chart colours. Primary and neutral come from Tabler's CSS variables so
 * they follow the theme (including the #206BC4 primary set in
 * styles/theme.css).
 *
 * The light blue is a fixed value (#206BC4 at 50% on white): ApexCharts
 * writes colours into SVG attributes, where CSS colour functions such as
 * color-mix() are not applied.
 */
export const chartColors = {
  primary: 'var(--tblr-primary)',
  primaryLight: '#90b5e2',
  neutral: 'var(--tblr-gray-300)',
} as const
