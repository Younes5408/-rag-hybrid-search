// Karma config — hardened against the flaky headless-browser launches that burned
// Phases 7 T4–T6 (spurious "Cannot start ChromeHeadless", stray port-9222 listeners,
// hangs after the success line). See needs_fix.md #4.
const fs = require('fs');
const path = require('path');

// Prefer the project-local Chrome for Testing (frontend/.browsers, installed via
// `npx @puppeteer/browsers install chrome@stable --path .browsers`); fall back to an
// explicit CHROME_BIN, then to system Edge.
function localChrome() {
  const root = path.join(__dirname, '.browsers', 'chrome');
  if (!fs.existsSync(root)) return null;
  for (const dir of fs.readdirSync(root)) {
    const exe = path.join(root, dir, 'chrome-win64', 'chrome.exe');
    if (fs.existsSync(exe)) return exe;
  }
  return null;
}

process.env.CHROME_BIN =
  localChrome() ||
  process.env.CHROME_BIN ||
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';

module.exports = function (config) {
  config.set({
    basePath: '',
    frameworks: ['jasmine', '@angular-devkit/build-angular'],
    plugins: [
      require('karma-jasmine'),
      require('karma-chrome-launcher'),
      require('karma-jasmine-html-reporter'),
      require('karma-coverage'),
      require('@angular-devkit/build-angular/plugins/karma'),
    ],
    client: {
      jasmine: {},
      clearContext: false, // leave Jasmine Spec Runner output visible in browser
    },
    jasmineHtmlReporter: {
      suppressAll: true, // removes the duplicated traces
    },
    coverageReporter: {
      dir: require('path').join(__dirname, './coverage/frontend'),
      subdir: '.',
      reporters: [{ type: 'html' }, { type: 'text-summary' }],
    },
    reporters: ['progress', 'kjhtml'],
    customLaunchers: {
      ChromeHeadlessNoSandbox: {
        base: 'ChromeHeadless',
        // --remote-debugging-port=0 picks an ephemeral port, overriding the
        // launcher default 9222 (stray listeners on 9222 broke runs repeatedly)
        flags: ['--no-sandbox', '--disable-gpu', '--remote-debugging-port=0'],
      },
    },
    browsers: ['ChromeHeadlessNoSandbox'],
    // generous timeouts: browser start + first contact were the flaky parts
    captureTimeout: 120000,
    browserNoActivityTimeout: 120000,
    browserDisconnectTimeout: 20000,
    browserDisconnectTolerance: 2,
    restartOnFileChange: true,
  });
};
