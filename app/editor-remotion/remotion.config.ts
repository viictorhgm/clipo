/**
 * Note: When using the Node.JS APIs, the config file
 * doesn't apply. Instead, pass options directly to the APIs.
 *
 * All configuration options: https://remotion.dev/docs/config
 */

import { Config } from "@remotion/cli/config";

Config.setRspack(true);
Config.setVideoImageFormat("jpeg");
Config.setOverwriteOutput(false); // CLIPØ: nunca sobrescrever saídas
// macOS 26: o chrome-headless-shell padrão fecha (GPU/ICU); Chrome for Testing funciona.
Config.setChromeMode("chrome-for-testing");
Config.setDefaultPremountInSeconds(2);
