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
    win.exports = win.exports || {};
    win.module = win.module || { exports: win.exports };
    win.eval(axe.source);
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
        // Log each violation to the Cypress Command Log with DOM element references
        violations.forEach((v) => {
          const nodes = v.nodes.map((node) => node.target.join(', ')).join(' | ');
          Cypress.log({
            name: 'a11y error!',
            displayName: `${v.id} (${v.impact})`,
            message: `${v.help} — Selectors: ${nodes}`,
            consoleProps: () => ({
              id: v.id,
              impact: v.impact,
              description: v.description,
              helpUrl: v.helpUrl,
              nodes: v.nodes,
            }),
          });
        });

        // Format detailed breakdown for the thrown error message
        const summary = violations
          .map((v) => {
            const nodeDetails = v.nodes
              .map(
                (n) =>
                  `  • Selector: ${n.target.join(' ')}\n    HTML: ${n.html}\n    Fix: ${n.failureSummary.replace(/\n+/g, ' ')}`
              )
              .join('\n');
            return `${v.id} (${v.impact}): ${v.description}\n  Help: ${v.helpUrl}\n${nodeDetails}`;
          })
          .join('\n\n');

        throw new Error(`${violations.length} accessibility violation(s) detected:\n\n${summary}`);
      }
    });
});
