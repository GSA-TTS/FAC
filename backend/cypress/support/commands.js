// ***********************************************
// This example commands.js shows you how to
// create various custom commands and overwrite
// existing commands.
//
// For more comprehensive examples of custom
// commands please read more here:
// https://on.cypress.io/custom-commands
// ***********************************************
//
//
// -- This is a parent command --
// Cypress.Commands.add('login', (email, password) => { ... })
//
//
// -- This is a child command --
// Cypress.Commands.add('drag', { prevSubject: 'element'}, (subject, options) => { ... })
//
//
// -- This is a dual command --
// Cypress.Commands.add('dismiss', { prevSubject: 'optional'}, (subject, options) => { ... })
//
//
// -- This will overwrite an existing command --
// Cypress.Commands.overwrite('visit', (originalFn, url, options) => { ... })
import 'cypress-file-upload';
import { testLoginGovLogin } from './login-gov.js';
import { testLogoutGov } from './logout-gov.js';
import 'cypress-downloadfile/lib/downloadFileCommand';
import axe from 'axe-core';

Cypress.Commands.add('login', () => {
  testLoginGovLogin();
});

Cypress.Commands.add('logout',() => {
  testLogoutGov();
});

function ensureAxe(win) {
  if (!win.axe) {
    // Provide CommonJS globals expected by axe.source
    win.exports = win.exports || {};
    win.module = win.module || { exports: win.exports };
    win.eval(axe.source);
    // If axe attached to module.exports instead of win.axe, expose it
    if (!win.axe && win.module.exports && win.module.exports.run) {
      win.axe = win.module.exports;
    }
  }
}

Cypress.Commands.add('injectAxe', () => {
  cy.window({ log: false }).then((win) => {
    ensureAxe(win);
  });
});

Cypress.Commands.add('checkA11y', (context, options, violationCallback) => {
  cy.window({ log: false })
    .then((win) => {
      ensureAxe(win);
      const target = context || win.document;
      const runOptions = options || {};
      return win.axe.run(target, runOptions);
    })
    .then(({ violations }) => {
      if (violationCallback) {
        violationCallback(violations);
      }
      if (violations.length) {
        const summary = violations
          .map((v) => `${v.id} (${v.impact}): ${v.description} [${v.nodes.length} nodes]`)
          .join('\n');
        throw new Error(`${violations.length} accessibility violation(s) detected:\n${summary}`);
      }
    });
});
