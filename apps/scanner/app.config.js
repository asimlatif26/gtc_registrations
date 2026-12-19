// Build-time settings on top of app.json.
//   GTC_GATE_API_URL  server the APK talks to by default (staff can change it on the sign-in screen).
module.exports = ({ config }) => {
  const apiUrl = process.env.GTC_GATE_API_URL || config.extra.apiUrl;
  return {
    ...config,
    extra: { ...config.extra, apiUrl },
    plugins: [...config.plugins, ["./plugins/withGateBuild", { cleartext: apiUrl.startsWith("http://") }]],
  };
};
