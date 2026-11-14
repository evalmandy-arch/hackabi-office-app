import type { CapacitorConfig } from '@capacitor/cli'
const config: CapacitorConfig = {
  appId: 'com.unifiedoffice.app',
  appName: 'Unified Office',
  webDir: 'dist',
  bundledWebRuntime: false,
  plugins: { SplashScreen: { launchShowDuration: 0 } }
}
export default config
