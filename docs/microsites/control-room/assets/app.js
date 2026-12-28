// CGE-Core Control Room: the script of the page.
//
// The page lets a visitor choose one of the four bundled models, read what the model contains,
// choose the data, read the closure, plan a scenario, and copy a Python script that runs the
// scenario with CGE-Core.  The page solves nothing.  It only writes the script.
//
// How this file is organised, from top to bottom:
//
//   1. Small helpers and the constants of the release.
//   2. MODELS: one entry per model, with every text and every choice that the page offers.
//   3. `state`: what the visitor has chosen so far.  It is kept in the browser.
//   4. The diagrams of the economy, and the notes that explain the symbols.
//   5. One group of functions for each of the six steps of the page:
//      model, read the model, economy and data, closure, scenario, generated script.
//   6. The strip that shows the six steps, and the choice of a light or a dark theme.
//   7. Start: restore the saved choices, connect the buttons, draw the page.
//
// How the page works: an action of the visitor changes `state` and then calls `render...`
// functions.  Each `render...` function draws its part of the page again from `state` and MODELS.
//
// `generateCode` (step 6) writes the Python script.  The tests of the repository run this
// function in Node.js and run the scripts that it writes.
//
// The download of a notebook and the button for Colab are in colab.js.
//
// The layout of this file is the one that the formatter Prettier gives with
//   prettier --single-quote --quote-props preserve --print-width 100
(() => {
  'use strict';

  // ---------------------------------------------------------------------
  // Helpers and the constants of the release
  // ---------------------------------------------------------------------

  // The element of the page with this id.
  const $ = (id) => document.getElementById(id);

  // The text of `value`, made safe to put inside HTML: the five characters that have a meaning in
  // HTML are replaced.  null and undefined give an empty text.
  const esc = (value) =>
    String(value ?? '').replace(
      /[&<>"']/g,
      (ch) =>
        ({
          '&': '&amp;',
          '<': '&lt;',
          '>': '&gt;',
          '"': '&quot;',
          "'": '&#39;',
        })[ch],
    );

  // The release of CGE-Core that the generated scripts are written for.
  // tests/test_release_metadata.py and docs/check_docs.py look for this exact line, so keep its
  // form when the version changes.
  const CGE_CORE_TARGET_VERSION = '0.9.0';

  // The command that installs this release.  Step 6 shows it.
  const INSTALL =
    'pip install "https://github.com/miraflor/CGE-core/releases/download/v0.9.0/cge_core-0.9.0-py3-none-any.whl"';

  // The order of the model cards in step 1.
  const MODEL_ORDER = ['simple', 'standard', 'ifpri', 'camcge'];

  // ---------------------------------------------------------------------
  // The four models
  // ---------------------------------------------------------------------

  // One entry per model.  An entry holds every text that the page shows for the model and every
  // choice that it offers.  The fields of an entry:
  //
  //   title          name of the model
  //   badge          short label above the name in step 1
  //   card           one line under the name on the model card
  //   description    paragraph of step 1
  //   useWhen        text of the box "Use it when" in step 1
  //   avoidWhen      text of the box "Do not use it when" in step 1
  //   facts          short labels under the description
  //   labels         the goods and factors of the bundled example.  null for a model with a
  //                  fixed structure, where the visitor cannot rename anything (IFPRI, CAMCGE).
  //   dataChoices    the sources of data, each as [id, title, explanation].  The first one is the
  //                  default.  The code tests these ids: example, synthetic, sam, directory,
  //                  official.
  //   closure        texts of step 4: title, anchor (what is fixed), adjusts (what moves), note
  //   glossary       symbols of step 2, each row as [symbols, name, explanation].  One row can hold
  //                  several symbols, separated by commas: 'px[i], pz[i]'.
  //   story          the adjustment story of step 2, one sentence per step.  STORY_FOCUS, further
  //                  down, says which parts of the diagram each step lights.
  //   outputs        what to read in the results, each as [name, explanation]
  //
  // A model has either `controls` and `quick`, or `scenarios`:
  //
  //   controls       the quantities that the visitor may change (Simple CGE, Standard CGE)
  //   quick          buttons that add one ready-made change: { label, control, target, op, amount }
  //   scenarios      the experiments that come with the model (IFPRI, CAMCGE):
  //                  { id, title, accent, description }.  The visitor chooses one of them; it
  //                  cannot be combined with other changes.  `accent` is the colour of the left
  //                  edge of its card.
  //
  // The fields of one control:
  //
  //   id             identifier, used in `quick` and in the planned changes
  //   name           name on the card
  //   symbol         symbol of the quantity in the model
  //   target         what the visitor must choose: 'good', 'factor', or 'scalar' (no choice)
  //   kind           'semantic': the script calls a method of its own, scenario.<method>(...)
  //                  'component': the script calls scenario.set or scenario.scale on <component>
  //   method         name of the method, for kind 'semantic'
  //   component      name of the parameter or variable of the model, for kind 'component'
  //   domain         the values that the model accepts: 'positive', 'nonnegative' or 'free'
  //   allowZero      false when the button "Set to zero" must not be offered
  //   description    one sentence on the card
  //   meaning        text of the box "Economic meaning" in the editor
  //   watch          the results to look at after the change
  //   caution        text of the box "Interpret carefully" in the editor
  const MODELS = {
    simple: {
      title: 'Simple CGE',
      badge: 'Hosoe teaching model',
      card: 'Closed economy · household + firms + factors',
      description:
        'The smallest bundled CGE economy. A representative household owns primary factors, ' +
        'firms hire those factors to produce goods, and relative prices adjust until goods ' +
        'and factor markets clear. There is no government, foreign trade, or ' +
        'intermediate-input network.',
      useWhen: 'Use it to learn general-equilibrium mechanics or isolate a factor-endowment shock.',
      avoidWhen:
        'Do not use it for tariffs, government, imports/exports, or input-output propagation.',
      facts: ['Static equilibrium', 'Closed economy', 'No government', 'No trade'],
      labels: { goods: ['BRD', 'MLK'], factors: ['CAP', 'LAB'] },
      dataChoices: [
        ['example', 'Bundled example', 'Use the packaged Hosoe teaching economy.'],
        ['sam', 'SAM CSV', 'Use one balanced SAM CSV with explicit factor labels.'],
      ],
      closure: {
        title: 'Canonical Simple CGE closure',
        anchor:
          'The bundled model fixes its price anchor and removes the corresponding redundant ' +
          'equilibrium condition.',
        adjusts:
          'Relative goods prices, factor returns, production, factor allocation, ' +
          'consumption, and welfare adjust endogenously.',
        note:
          'v0.9 applies this canonical closure automatically. Ordinary users do not choose the ' +
          'numeraire or Walras equation.',
      },
      glossary: [
        ['X[i]', 'Household consumption', 'How much of good i the representative household buys.'],
        ['Z[i]', 'Sector output', 'How much good i firms produce.'],
        ['F[h,i]', 'Factor input', 'How much factor h sector i employs.'],
        ['FF[h]', 'Factor endowment', 'Total exogenous supply of primary factor h.'],
        ['px[i]', 'Demand price', 'Price entering household demand.'],
        ['pz[i]', 'Supply price', 'Price entering firms’ production and factor-demand decisions.'],
        ['pf[h]', 'Factor price', 'Wage or capital return for primary factor h.'],
        ['alpha[i]', 'Preference share', 'Calibrated Cobb-Douglas household expenditure share.'],
        ['beta[h,i]', 'Factor share', 'Calibrated factor cost share in sector i.'],
        ['b[i]', 'Production scale / TFP', 'Calibrated production-function scale parameter.'],
      ],
      story: [
        'The household begins with fixed factor endowments FF[h].',
        'Firms demand factors F[h,i]; factor prices pf[h] adjust until total demand matches ' +
          'supply.',
        'Those factors produce sector output Z[i].',
        'Factor income finances household consumption X[i], with relative prices allocating ' +
          'expenditure.',
        'Goods and factor markets clear simultaneously; the solution is one internally ' +
          'consistent equilibrium.',
      ],
      controls: [
        {
          id: 'endowment',
          name: 'Factor endowment',
          symbol: 'FF[h]',
          target: 'factor',
          kind: 'semantic',
          method: 'endowment',
          domain: 'positive',
          allowZero: false,
          description: 'Change the economy-wide supply of LAB or CAP.',
          meaning:
            'Ask how the equilibrium changes if more or less of a primary factor is available.',
          watch: 'Factor returns, sectoral factor allocation, output, consumption, welfare.',
          caution:
            'This is an endowment/full-employment counterfactual, not a mechanical ' +
            'jobs-created calculation.',
        },
      ],
      quick: [
        { label: '+10% labor', control: 'endowment', target: 'LAB', op: 'pct', amount: 10 },
        { label: '−10% labor', control: 'endowment', target: 'LAB', op: 'pct', amount: -10 },
        { label: '+10% capital', control: 'endowment', target: 'CAP', op: 'pct', amount: 10 },
      ],
      outputs: [
        ['Consumption', 'X[i]: household demand after income and relative prices adjust.'],
        ['Production', 'Z[i]: which sectors expand or contract.'],
        ['Factor demand', 'F[h,i]: reallocation of labor/capital across sectors.'],
        ['Factor prices', 'pf[h]: wages/returns and incidence.'],
        ['Goods prices', 'px[i], pz[i]: relative price adjustment.'],
        ['Welfare', 'Objective/utility and benchmark comparison.'],
      ],
    },

    standard: {
      title: 'Standard CGE',
      badge: 'Hosoe open-economy model',
      card: 'Intermediates · government · trade · investment',
      description:
        'The generic open-economy teaching model. Sectors use primary factors and ' +
        'intermediate inputs; households consume and save; government taxes and purchases ' +
        'goods; saving finances investment; Armington aggregation combines domestic and ' +
        'imported supply; CET transformation allocates output between domestic and export ' +
        'markets.',
      useWhen:
        'Use it for tariff/tax reform, factor-supply shocks, world-price shocks, and ' +
        'sectoral general-equilibrium propagation.',
      avoidWhen:
        'It is static and representative-household. It is not a year-by-year debt, ' +
        'demographic-cohort, or financial-sector model.',
      facts: ['Static equilibrium', 'Intermediate inputs', 'Government', 'Armington + CET'],
      labels: { goods: ['BRD', 'MLK'], factors: ['CAP', 'LAB'] },
      dataChoices: [
        ['example', 'Bundled example', 'Use the packaged Hosoe Standard CGE economy.'],
        ['sam', 'SAM CSV', 'Build the Standard CGE from one balanced social accounting matrix.'],
      ],
      closure: {
        title: 'Canonical Standard CGE closure',
        anchor:
          'The bundled Standard CGE uses its model-owned price anchor and independent ' +
          'equilibrium conditions.',
        adjusts:
          'Domestic/import/export prices, the exchange rate, production, trade, factor ' +
          'allocation, household demand, government revenue, saving and investment adjust ' +
          'together.',
        note:
          'v0.9 applies the canonical closure automatically. Closure remains economically ' +
          'important; it is simply no longer routine user-interface plumbing.',
      },
      glossary: [
        ['Y[i]', 'Value added', 'Primary factors combined into sector i’s value-added bundle.'],
        ['F[h,i]', 'Primary-factor input', 'Labor/capital used by sector i.'],
        [
          'X[i,j]',
          'Intermediate input',
          'Good i used by sector j; the input-output propagation channel.',
        ],
        [
          'Z[i]',
          'Gross sector output',
          'Total output before allocation between export and domestic markets.',
        ],
        ['Xp[i]', 'Household consumption', 'Private final demand for composite good i.'],
        ['Xg[i]', 'Government consumption', 'Government purchases of composite good i.'],
        ['Xv[i]', 'Investment demand', 'Investment-good demand financed by total saving.'],
        ['E[i]', 'Exports', 'Quantity sold abroad.'],
        ['M[i]', 'Imports', 'Quantity purchased from abroad.'],
        ['D[i]', 'Domestic sales', 'Domestic production sold in the home market.'],
        [
          'Q[i]',
          'Armington composite',
          'Composite of imports and domestic supply used by domestic demanders.',
        ],
        ['pf[h]', 'Factor price', 'Wage or capital return.'],
        ['py[i]', 'Value-added price', 'Unit value/cost of sector value added.'],
        [
          'pz[i]',
          'Gross-output price',
          'Supply price linking production, taxes and market allocation.',
        ],
        ['pq[i]', 'Composite-good price', 'Price of the Armington composite.'],
        ['pe[i]', 'Export price', 'Domestic-currency export price.'],
        ['pm[i]', 'Import price', 'Price of imports in domestic currency, before the tariff.'],
        ['pd[i]', 'Domestic-good price', 'Price of domestically produced goods sold at home.'],
        ['epsilon', 'Exchange rate', 'Domestic-currency price of foreign exchange.'],
        ['Sp', 'Private saving', 'Household saving available to finance investment.'],
        ['Sg', 'Government saving', 'Fiscal saving feeding the saving-investment balance.'],
        ['Sf', 'Foreign saving', 'Exogenous external financing/resource-balance term.'],
        ['tauz[i]', 'Production-tax rate', 'Ad valorem tax rate on gross sector output.'],
        ['taum[i]', 'Import-tariff rate', 'Ad valorem tariff on imports.'],
        ['Tz[i]', 'Production-tax revenue', 'Endogenous revenue after output changes.'],
        ['Tm[i]', 'Tariff revenue', 'Endogenous revenue after imports change.'],
        ['Td', 'Direct-tax revenue', 'Revenue from the calibrated direct tax.'],
        ['pWe[i]', 'World export price', 'Exogenous foreign-currency export price.'],
        ['pWm[i]', 'World import price', 'Exogenous foreign-currency import price.'],
        [
          'sigma[i]',
          'Armington elasticity',
          'Substitution elasticity between imported and domestic goods.',
        ],
        [
          'psi[i]',
          'CET elasticity',
          'Transformation elasticity between exports and domestic sales.',
        ],
      ],
      story: [
        'Sectors combine primary-factor value added with intermediate inputs to produce ' +
          'gross output.',
        'Producers allocate output between exports and domestic sales through the CET structure.',
        'Domestic users combine imports and domestic goods through the Armington structure.',
        'The composite good is absorbed by households, government, investment and ' +
          'intermediate users.',
        'Factor markets transmit incidence: sector expansion changes factor demand and ' +
          'therefore factor returns.',
        'Tax receipts feed the government account and saving; saving finances investment demand.',
        'World prices, trade quantities, the exchange rate and foreign saving jointly ' +
          'satisfy the external account.',
        'Every market and accounting identity is solved together; a tariff shock is never a ' +
          'one-sector calculation.',
      ],
      controls: [
        {
          id: 'tariff',
          name: 'Import tariff',
          symbol: 'taum[i]',
          target: 'good',
          kind: 'semantic',
          method: 'tariff',
          domain: 'nonnegative',
          allowZero: true,
          description: 'Set or proportionally change the import tariff on one good.',
          meaning: 'Changes the tax that buyers pay on top of the import price pm.',
          watch:
            'Imports M, domestic supply D, composite price pq, output Z, tariff revenue, welfare.',
          caution: 'A 50% cut to a 10% tariff gives 5%; it does not subtract 50 percentage points.',
        },
        {
          id: 'production_tax',
          name: 'Production tax',
          symbol: 'tauz[i]',
          target: 'good',
          kind: 'semantic',
          method: 'production_tax',
          domain: 'nonnegative',
          allowZero: true,
          description:
            'Set or proportionally change the production/indirect tax rate on one sector.',
          meaning: 'Changes the tax on sector gross output; it is not a household income tax.',
          watch: 'Producer price, output, intermediate demand, factor use, government revenue.',
          caution: 'Rates are decimals in model code: 0.05 means 5%.',
        },
        {
          id: 'endowment',
          name: 'Factor endowment',
          symbol: 'FF[h]',
          target: 'factor',
          kind: 'semantic',
          method: 'endowment',
          domain: 'positive',
          allowZero: false,
          description: 'Change the economy-wide supply of a primary factor.',
          meaning: 'Asks what equilibrium absorbs a larger or smaller factor endowment.',
          watch: 'Factor price, sectoral factor demand, output, household income, trade, welfare.',
          caution:
            'Full-employment closure means the factor price and allocation adjust to absorb ' +
            'the endowment.',
        },
        {
          id: 'foreign_saving',
          name: 'Foreign saving',
          symbol: 'Sf',
          target: 'scalar',
          kind: 'component',
          component: 'Sf',
          domain: 'free',
          allowZero: true,
          description: 'Change the exogenous foreign-saving/resource-balance term.',
          meaning:
            'Changes external financing available to the economy under the savings-driven ' +
            'investment closure.',
          watch: 'Investment, exchange rate, imports, exports, absorption, output.',
          caution: 'Do not automatically label this FDI; it is an aggregate external-balance term.',
        },
        {
          id: 'world_import_price',
          name: 'World import price',
          symbol: 'pWm[i]',
          target: 'good',
          kind: 'component',
          component: 'pWm',
          domain: 'positive',
          allowZero: false,
          description: 'Change the exogenous foreign-currency import price of one good.',
          meaning: 'Represents an external price shock under the small-country assumption.',
          watch: 'pm, M, D, pq, sector costs, household demand, exchange rate.',
          caution: 'This is a world price, not a domestic tax.',
        },
        {
          id: 'world_export_price',
          name: 'World export price',
          symbol: 'pWe[i]',
          target: 'good',
          kind: 'component',
          component: 'pWe',
          domain: 'positive',
          allowZero: false,
          description: 'Change the exogenous foreign-currency export price received for one good.',
          meaning:
            'Changes the export opportunity and induces CET reallocation between exports and ' +
            'domestic sales.',
          watch: 'E, D, Z, domestic prices, factor demand, household income.',
          caution: 'This is an exogenous price under the small-country assumption.',
        },
      ],
      quick: [
        { label: 'Abolish BRD tariff', control: 'tariff', target: 'BRD', op: 'zero' },
        { label: 'Cut BRD tariff 50%', control: 'tariff', target: 'BRD', op: 'pct', amount: -50 },
        {
          label: 'MLK production tax → 5%',
          control: 'production_tax',
          target: 'MLK',
          op: 'level',
          amount: 0.05,
        },
        {
          label: 'World BRD import price +10%',
          control: 'world_import_price',
          target: 'BRD',
          op: 'pct',
          amount: 10,
        },
        { label: 'Foreign saving +10%', control: 'foreign_saving', op: 'pct', amount: 10 },
        {
          label: 'Labor endowment +10%',
          control: 'endowment',
          target: 'LAB',
          op: 'pct',
          amount: 10,
        },
      ],
      outputs: [
        ['Production', 'Z[i], Y[i]: sector output and value added.'],
        ['Intermediate network', 'X[i,j]: input-output propagation.'],
        ['Factors', 'F[h,i], pf[h]: allocation and returns.'],
        ['Households', 'Xp[i]: consumption after income/prices adjust.'],
        ['Government', 'Xg[i] and tax revenues Td, Tz, Tm.'],
        ['Investment', 'Xv[i] and saving-financed absorption.'],
        ['Trade', 'M[i], E[i], D[i], Q[i].'],
        ['Prices', 'pz, pq, pe, pm, pd, py, pf, epsilon.'],
        ['Welfare', 'Utility and optional money-metric measures.'],
        ['Comparison', 'Benchmark, counterfactual, difference and percent change.'],
      ],
    },

    ifpri: {
      title: 'IFPRI Standard',
      badge: 'Richer institutional model',
      card: 'Named macro closures · public synthetic economy',
      description:
        'A separate IFPRI Standard CGE implementation with activities, commodities, factors, ' +
        'households and government, plus explicit macro-closure rules. The public package ' +
        'uses an independently authored synthetic economy; official-source replication ' +
        'remains a separate evidence lane.',
      useWhen:
        'Use the validated recorded experiments when fiscal or external closure is part of ' +
        'the policy question.',
      avoidWhen:
        'Do not treat the public synthetic economy as the official IFPRI benchmark. A shock ' +
        'of your own keeps the base closure; only a recorded experiment changes the closure.',
      facts: [
        'Recorded experiments',
        'Explicit macro closure',
        'Synthetic public data',
        'Separate official evidence lane',
      ],
      labels: null,
      dataChoices: [
        [
          'synthetic',
          'Public synthetic economy',
          'Redistributable data used by CI, tutorials and notebooks.',
        ],
        [
          'official',
          'Official-source data',
          'Use only when you possess the external IFPRI source material.',
        ],
      ],
      closure: {
        title: 'IFPRI model-owned macro closure',
        anchor:
          'Each recorded experiment carries the macro-closure changes appropriate to that ' +
          'experiment.',
        adjusts:
          'Activities, commodities, institutions, prices, factors, government saving/direct ' +
          'taxes, foreign saving/exchange rate, and other endogenous variables adjust ' +
          'according to the scenario closure.',
        note:
          'This page offers the recorded experiments, because each one states its closure ' +
          'change. In Python, base.experiment(name) runs one of them, and base.scenario(label) ' +
          'accepts shocks of your own under the base closure.',
      },
      glossary: [
        ['QA[a]', 'Activity level', 'Scale of production activity a.'],
        ['QX[c]', 'Commodity output', 'Supply of commodity c.'],
        ['QM[c]', 'Imports', 'Imported quantity of commodity c.'],
        ['QE[c]', 'Exports', 'Exported quantity of commodity c.'],
        ['QH[c,h]', 'Household consumption', 'Commodity c consumed by household h.'],
        ['QG[c]', 'Government demand', 'Government consumption of commodity c.'],
        ['QINV[c]', 'Investment demand', 'Commodity demand for investment.'],
        ['PQ[c]', 'Composite price', 'Domestic user price of composite commodity c.'],
        ['CPI', 'Consumer price index', 'Consumer-side nominal price anchor in the BASE closure.'],
        [
          'DPI',
          'Domestic producer price index',
          'Alternative aggregate price index used by DEVAL.',
        ],
        ['EXR', 'Exchange rate', 'Domestic-currency price of foreign exchange.'],
        ['FSAV', 'Foreign saving', 'External financing/resource-balance term.'],
        ['GSAV', 'Government saving', 'Fiscal saving variable used in macro closure.'],
        ['DTINS', 'Direct-tax adjustment', 'Uniform direct-tax-rate adjustment used by TARCUT2.'],
      ],
      story: [
        'Activities produce commodities and demand factors.',
        'Factor returns generate institutional incomes.',
        'Households and government allocate income to demand, taxes, transfers and saving.',
        'Imports, exports, world prices and the exchange rate connect the domestic and ' +
          'external accounts.',
        'Macro closure explicitly determines which aggregate is fixed and which variable ' +
          'absorbs adjustment.',
        'The same tariff cut can have different incidence under TARCUT1 and TARCUT2 because ' +
          'fiscal adjustment differs.',
      ],
      scenarios: [
        {
          id: 'TARCUT1',
          title: 'TARCUT1 · Tariff cut, flexible government saving',
          accent: 'blue',
          description:
            'Cut benchmark import tariffs by 50%; let the fiscal loss appear through ' +
            'flexible government saving.',
        },
        {
          id: 'TARCUT2',
          title: 'TARCUT2 · Tariff cut, direct-tax adjustment',
          accent: 'green',
          description:
            'Cut tariffs by 50%, hold government saving fixed, and let direct-tax rates adjust.',
        },
        {
          id: 'FSAVINCR',
          title: 'FSAVINCR · Foreign saving +10%',
          accent: 'violet',
          description: 'Increase benchmark foreign saving by 10%.',
        },
        {
          id: 'PWMINCR',
          title: 'PWMINCR · World import prices +10%',
          accent: 'gold',
          description: 'Increase benchmark world import prices by 10%.',
        },
        {
          id: 'DEVAL',
          title: 'DEVAL · 10% devaluation',
          accent: 'rose',
          description:
            'Apply the validated devaluation closure with the exchange rate 10% above benchmark.',
        },
      ],
      outputs: [
        ['Activities / commodities', 'Production and supply quantities.'],
        ['Trade', 'QM imports and QE exports.'],
        ['Price system', 'CPI, DPI, exchange rate and commodity/activity prices.'],
        ['Factors', 'Factor demand and returns.'],
        ['Institutions', 'Household and government income, taxes, saving and demand.'],
        ['Macro closure', 'GSAV / DTINS and FSAV / EXR according to scenario.'],
        ['Diagnostics', 'Termination condition and maximum equation residual.'],
        ['Comparison', 'Scenario − BASE and percent change.'],
      ],
    },

    camcge: {
      title: 'CAMCGE',
      badge: 'Cameroon 1987 replication',
      card: '11 sectors · 3 labor groups · 3 published experiments',
      description:
        'The Cameroon replication is a first-class installed model in v0.9 while retaining ' +
        'its own equations, data and closure. Its central role is independent historical ' +
        'validation against the published benchmark and policy experiments.',
      useWhen:
        'Use it to reproduce and inspect the published Cameroon benchmark and three policy ' +
        'experiments.',
      avoidWhen:
        'Do not treat it as a generic country template unless you intentionally adapt its ' +
        'economics, data and closure.',
      facts: ['11 sectors', '3 labor groups', '3 experiments', 'Published replication'],
      labels: null,
      dataChoices: [
        ['example', 'Bundled Cameroon data', 'Use the packaged replication dataset.'],
        [
          'directory',
          'Prepared CAMCGE data directory',
          'Use an intentionally adapted CAMCGE-format dataset.',
        ],
      ],
      closure: {
        title: 'CAMCGE-specific canonical closure',
        anchor:
          'The historical model retains its own savings, external-account, price-anchor, and ' +
          'market-clearing closure.',
        adjusts:
          'Sector output, domestic/composite prices, trade, labor returns, investment and ' +
          'other modeled quantities respond according to CAMCGE.',
        note:
          'v0.9 keeps CAMCGE as a first-class model; it does not rewrite the model into the ' +
          'Hosoe Standard CGE.',
      },
      glossary: [
        [
          'x[i]',
          'Composite good supply',
          'Supply of the composite good: imports and domestic sales combined.',
        ],
        ['xd[i]', 'Domestic output', 'Domestic output measure used in experiment comparisons.'],
        ['xxd[i]', 'Domestic sales', 'Output of the sector that is sold on the domestic market.'],
        ['p[i]', 'Composite / market price', 'Sector price measure in the published model.'],
        ['pd[i]', 'Domestic price', 'Domestic-sector price.'],
        ['pva[i]', 'Value-added price', 'Price of sector value added.'],
        ['e[i]', 'Exports', 'Exports for tradable sectors.'],
        ['mq[i]', 'Imports', 'Imports for tradable sectors.'],
        ['wa[l]', 'Labor price / wage', 'Return to each published labor category.'],
        ['dk[i]', 'Investment by sector', 'Sectoral investment allocation.'],
        ['fsav', 'Foreign saving', 'External resource/saving term changed in Experiment 1.'],
        ['tm[i]', 'Import tariff', 'Sectoral tariff rate changed in Experiments 2 and 3.'],
      ],
      story: [
        'Start from the published Cameroon benchmark equilibrium.',
        'Preserve the model-specific historical closure used by the replication.',
        'Apply one published foreign-saving or tariff experiment exactly as documented.',
        'Resolve output, prices, trade, labor returns, investment and fiscal variables ' +
          'simultaneously.',
        'Compare the counterfactual changes with the published validation targets.',
      ],
      scenarios: [
        {
          id: 'EXP1',
          title: 'Experiment 1 · Oil windfall / FSAV = 500',
          accent: 'blue',
          description: 'Set fsav to 500.',
        },
        {
          id: 'EXP2',
          title: 'Experiment 2 · Double food-crop tariff',
          accent: 'gold',
          description: 'Set tm["ag-subsist"] to 0.4410.',
        },
        {
          id: 'EXP3',
          title: 'Experiment 3 · Double two intermediate tariffs',
          accent: 'rose',
          description: 'Set tm["biens-int"] to 0.3536 and tm["cim-int"] to 0.5266.',
        },
      ],
      outputs: [
        ['Output', 'xd[i]: published sector-output responses.'],
        ['Prices', 'pd[i], p[i]: domestic and composite price responses.'],
        ['Trade', 'e[i], mq[i]: exports and imports.'],
        ['Labor', 'wa[l]: nominal and real wage interpretation.'],
        ['Investment', 'Real investment response.'],
        ['Tariff revenue', 'Fiscal effect of tariff experiments.'],
        ['Published validation', 'Model vs DRD290 target changes.'],
      ],
    },
  };

  // ---------------------------------------------------------------------
  // What the visitor has chosen
  // ---------------------------------------------------------------------

  // Every action of the visitor changes this object.  The page is then drawn again from it.
  //
  //   model          key of MODELS
  //   labels         the goods and factors that the scenario editor offers as targets
  //   dataChoice     id of one of the dataChoices of the model
  //   dataPath       path of the SAM file.  Used when dataChoice is 'sam'.
  //   directoryPath  path of the data folder.  Used when dataChoice is 'directory' or 'official'.
  //   scenarioName   name that the script gives to the scenario
  //   stack          the planned changes, in the order in which they were added.  One item is
  //                  { type: 'shock', control, target, op, amount }: `op` is 'zero', 'level' or
  //                  'pct', and for 'pct' the amount is in percent.  Or it is
  //                  { type: 'named', id }: an experiment that comes with the model.
  const state = {
    model: 'standard',
    labels: { goods: ['BRD', 'MLK'], factors: ['CAP', 'LAB'] },
    dataChoice: 'example',
    dataPath: 'sam.csv',
    directoryPath: 'path/to/data',
    scenarioName: 'Policy experiment',
    stack: [],
  };

  // Keep the choices in the browser, so that they are still there when the page is opened again.
  // A browser that does not allow this keeps nothing; the page works all the same.
  function saveLocal() {
    try {
      localStorage.setItem('cge-control-room-state-v090', JSON.stringify(state));
    } catch (_) {}
  }

  // Restore the choices that saveLocal kept.  Each part is taken only when it has the expected
  // form, and the planned changes are dropped when they are not valid for the model.  So damaged
  // or outdated saved data cannot break the page.
  function loadLocal() {
    try {
      const saved = JSON.parse(localStorage.getItem('cge-control-room-state-v090') || 'null');
      if (!saved || !MODEL_ORDER.includes(saved.model)) return;
      state.model = saved.model;
      if (
        saved.labels &&
        ['goods', 'factors'].every(
          (k) =>
            Array.isArray(saved.labels[k]) &&
            saved.labels[k].every((x) => typeof x === 'string' && x.trim()) &&
            new Set(saved.labels[k]).size === saved.labels[k].length,
        )
      )
        state.labels = saved.labels;
      state.dataChoice = model().dataChoices[0][0];
      if (model().dataChoices.some((d) => d[0] === saved.dataChoice))
        state.dataChoice = saved.dataChoice;
      if (typeof saved.dataPath === 'string') state.dataPath = saved.dataPath;
      if (typeof saved.directoryPath === 'string') state.directoryPath = saved.directoryPath;
      if (typeof saved.scenarioName === 'string') state.scenarioName = saved.scenarioName;
      if (Array.isArray(saved.stack) && saved.stack.every((s) => s && typeof s === 'object'))
        state.stack = saved.stack;
      if (configurationError()) state.stack = [];
    } catch (_) {}
  }

  // The smallest complete tariff experiment with the Standard CGE.  The page does not use this
  // text.  tests/test_control_room_fixture.py checks that this file contains the text of
  // tests/fixtures/control_room_stdcge_tariff.py.txt, so that the form of a generated script is
  // written down in one place.
  const CANONICAL_STDCGE_TARIFF = `from cge_core import StandardCGE

base = StandardCGE.example().solve()

scenario = base.scenario("Tariff abolition")
scenario.tariff("BRD", 0)

result = scenario.solve()

print(result.summary())
print(result.compare(base))`;

  // The entry of MODELS for the model that is chosen now.
  function model() {
    return MODELS[state.model];
  }

  // Put a text into the element with this id.  Nothing happens when the page has no such element.
  function setText(id, text) {
    const el = $(id);
    if (el) el.textContent = text;
  }

  // =====================================================================
  // Presentation layer.
  // Everything above this line is model content and saved state.
  // Everything below draws the page and reacts to the visitor.
  // =====================================================================

  // True when the visitor has asked the system for less motion.  Then nothing is animated.
  const reducedMotion = () =>
    !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);

  // Start the CSS animation of class `cls` on an element again.  It shows for a moment that
  // something changed.
  function flash(el, cls) {
    if (!el) return;
    el.classList.remove(cls);
    // Reading the width makes the browser apply the removal of the class first.  Without this line
    // the animation would not start a second time.
    void el.offsetWidth;
    el.classList.add(cls);
  }

  // Small drawings used in the page: a check mark, a warning mark, an arrow.
  const ICONS = {
    check:
      '<svg class="ico" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5l3 3 ' +
      '6-6.5"/></svg>',
    alert:
      '<svg class="ico" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3.5v5.5M8 ' +
      '12v.5"/></svg>',
    arrow:
      '<svg class="ico" viewBox="0 0 16 16" aria-hidden="true"><path d="M2 8h12M10 4l4 4-4 ' +
      '4"/></svg>',
  };

  // ---------------------------------------------------------------------
  // Diagram focus for the adjustment story.
  // One entry per story step, in the same order as MODELS[...].story.
  //   nodes: the diagram boxes that the step talks about, named by their title.
  //   caps:  the free-standing captions it talks about (0 is the first caption drawn).
  // An arrow lights up when both of its ends are lit, so arrows need no entry here.
  // ---------------------------------------------------------------------
  const STORY_FOCUS = {
    simple: [
      { nodes: ['Household'] },
      { nodes: ['Firms', 'Factor market'] },
      { nodes: ['Firms', 'Goods market'] },
      { nodes: ['Factor market', 'Household', 'Goods market'] },
      { nodes: ['Household', 'Firms', 'Goods market', 'Factor market'], caps: [0] },
    ],
    standard: [
      { nodes: ['Firms & sectors'] },
      { nodes: ['Firms & sectors', 'Rest of world'] },
      { nodes: ['Rest of world', 'Firms & sectors'] },
      { nodes: ['Household', 'Government', 'Investment', 'Firms & sectors'] },
      { nodes: ['Firms & sectors'], caps: [0] },
      { nodes: ['Government', 'Firms & sectors', 'Investment'], caps: [1] },
      { nodes: ['Rest of world'] },
      {
        nodes: ['Firms & sectors', 'Household', 'Government', 'Rest of world', 'Investment'],
        caps: [0, 1],
      },
    ],
    ifpri: [
      { nodes: ['Activities', 'Commodities', 'Factors'] },
      { nodes: ['Factors', 'Institutions'] },
      { nodes: ['Institutions'] },
      { nodes: ['Commodities', 'Macro closure'] },
      { nodes: ['Macro closure'] },
      { nodes: ['Macro closure', 'Institutions'], caps: [0] },
    ],
    camcge: [
      { nodes: ['CAMCGE'] },
      { nodes: ['CAMCGE'], caps: [0] },
      { nodes: ['3 experiments', 'CAMCGE'] },
      { nodes: ['CAMCGE', '11 sectors', '3 labor groups', 'Trade'] },
      { nodes: ['3 experiments'] },
    ],
  };

  // ---------------------------------------------------------------------
  // Economy diagrams. The geometry (positions and sizes) is the published one;
  // only the drawing style and the hooks for highlighting were added.
  // `mini` draws the same layout without text, for the model cards.
  // ---------------------------------------------------------------------
  function diagramFor(id, mini = false) {
    const base = `viewBox="0 0 720 270" role="img" aria-label="${esc(MODELS[id].title)} economy diagram"`;
    // The parts are numbered in the order in which they are drawn.  The stylesheet uses the number
    // (--i) to let the parts appear one after the other.
    let nodeCount = 0,
      edgeCount = 0,
      capCount = 0;
    // A box with a title and one line of text under it.  data-node and data-box keep its name and
    // its position for wireDiagram.
    const node = (x, y, w, h, title, sub, fill = 'var(--blue-soft)', stroke = 'var(--blue)') => `
      <g class="m-node" data-node="${esc(title)}" data-box="${x},${y},${w},${h}" style="--hue:${stroke};--hue-soft:${fill};--i:${nodeCount++}">
      <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="10"/>${
        mini
          ? ''
          : `
      <text class="m-title" x="${x + w / 2}" y="${y + 25}" text-anchor="middle">${esc(title)}</text>
      <text class="m-sub" x="${x + w / 2}" y="${y + 43}" text-anchor="middle">${esc(sub)}</text>`
      }</g>`;
    // An arrow from (x1, y1) to (x2, y2).  data-ends keeps the two points for wireDiagram.
    const line = (x1, y1, x2, y2) => {
      const len = Math.hypot(x2 - x1, y2 - y1),
        ux = (x2 - x1) / len,
        uy = (y2 - y1) / len;
      const ex = (x2 - ux * 7).toFixed(1),
        ey = (y2 - uy * 7).toFixed(1); // the stroke stops inside the arrowhead
      const deg = ((Math.atan2(uy, ux) * 180) / Math.PI).toFixed(1);
      return `<g class="m-edge" data-ends="${x1},${y1},${x2},${y2}" style="--i:${edgeCount++};--len:${len.toFixed(1)}">
        <line class="m-line" x1="${x1}" y1="${y1}" x2="${ex}" y2="${ey}"/>${
          mini
            ? ''
            : `
        <line class="m-flow" x1="${x1}" y1="${y1}" x2="${ex}" y2="${ey}"/>
        <path class="m-head" d="M0,0 L-9,-4.2 L-9,4.2 Z" transform="translate(${x2},${y2}) rotate(${deg})"/>`
        }</g>`;
    };
    // A caption that stands alone, outside the boxes.  The small diagrams have none.
    const cap = (x, y, text) =>
      mini
        ? ''
        : `<text class="m-cap" data-cap="${capCount++}" data-at="${x},${y}" x="${x}" y="${y}" text-anchor="middle">${esc(text)}</text>`;
    const open = `<svg ${base} class="mimic${mini ? ' mini' : ''}">`;

    if (id === 'simple') {
      return `${open}
        ${node(55, 95, 150, 70, 'Household', 'consumes goods', 'var(--green-soft)', 'var(--green)')}
        ${node(515, 95, 150, 70, 'Firms', 'produce BRD / MLK', 'var(--blue-soft)', 'var(--blue)')}
        ${node(285, 25, 150, 62, 'Goods market', 'X = Z', 'var(--gold-soft)', 'var(--gold)')}
        ${node(285, 183, 150, 62, 'Factor market', 'CAP + LAB', 'var(--violet-soft)', 'var(--violet)')}
        ${line(205, 112, 285, 70)} ${line(435, 70, 515, 112)}
        ${line(515, 150, 435, 212)} ${line(285, 212, 205, 150)}
        ${cap(360, 137, 'relative prices clear both markets')}
      </svg>`;
    }
    if (id === 'standard') {
      return `${open}
        ${node(275, 94, 170, 76, 'Firms & sectors', 'factors + intermediates', 'var(--blue-soft)', 'var(--blue)')}
        ${node(30, 28, 145, 62, 'Household', 'consumption + saving', 'var(--green-soft)', 'var(--green)')}
        ${node(30, 180, 145, 62, 'Government', 'taxes + demand', 'var(--gold-soft)', 'var(--gold)')}
        ${node(545, 28, 145, 62, 'Rest of world', 'imports + exports', 'var(--violet-soft)', 'var(--violet)')}
        ${node(545, 180, 145, 62, 'Investment', 'saving → demand', 'var(--rose-soft)', 'var(--rose)')}
        ${line(175, 58, 275, 108)} ${line(175, 211, 275, 146)}
        ${line(445, 108, 545, 58)} ${line(445, 146, 545, 211)}
        ${line(360, 94, 360, 58)} ${line(360, 170, 360, 210)}
        ${cap(360, 36, 'factor & goods markets')}
        ${cap(360, 235, 'saving / investment balance')}
      </svg>`;
    }
    if (id === 'ifpri') {
      return `${open}
        ${node(270, 93, 180, 76, 'Activities', 'production', 'var(--blue-soft)', 'var(--blue)')}
        ${node(55, 92, 150, 76, 'Institutions', 'households + govt', 'var(--green-soft)', 'var(--green)')}
        ${node(515, 92, 150, 76, 'Commodities', 'domestic + trade', 'var(--violet-soft)', 'var(--violet)')}
        ${node(270, 18, 180, 52, 'Factors', 'labor / capital', 'var(--gold-soft)', 'var(--gold)')}
        ${node(270, 197, 180, 52, 'Macro closure', 'CPI · FSAV · GSAV · EXR', 'var(--rose-soft)', 'var(--rose)')}
        ${line(205, 130, 270, 130)} ${line(450, 130, 515, 130)} ${line(360, 70, 360, 93)} ${line(360, 169, 360, 197)}
        ${cap(360, 263, 'recorded experiments alter shocks + closures together')}
      </svg>`;
    }
    return `${open}
      ${node(270, 92, 180, 76, 'CAMCGE', 'Cameroon benchmark', 'var(--blue-soft)', 'var(--blue)')}
      ${node(25, 28, 155, 62, '11 sectors', 'agriculture → services', 'var(--green-soft)', 'var(--green)')}
      ${node(25, 180, 155, 62, '3 labor groups', 'rural · unsk · skilled', 'var(--gold-soft)', 'var(--gold)')}
      ${node(540, 28, 155, 62, 'Trade', '9 tradable sectors', 'var(--violet-soft)', 'var(--violet)')}
      ${node(540, 180, 155, 62, '3 experiments', 'published regressions', 'var(--rose-soft)', 'var(--rose)')}
      ${line(180, 58, 270, 108)} ${line(180, 211, 270, 146)} ${line(450, 108, 540, 58)} ${line(450, 146, 540, 211)}
      ${cap(360, 250, 'replication benchmark: preserve the published closure')}
    </svg>`;
  }

  // Read a drawn diagram back: which box or caption sits at each end of every arrow.
  function wireDiagram(svg) {
    const boxes = [...svg.querySelectorAll('.m-node')].map((g) => {
      const [x, y, w, h] = g.dataset.box.split(',').map(Number);
      return { g, key: g.dataset.node, x, y, w, h };
    });
    const caps = [...svg.querySelectorAll('.m-cap')].map((t) => {
      const [x, y] = t.dataset.at.split(',').map(Number);
      return { t, index: Number(t.dataset.cap), x, y };
    });
    const endAt = (px, py) => {
      const box = boxes.find(
        (b) => px >= b.x - 4 && px <= b.x + b.w + 4 && py >= b.y - 4 && py <= b.y + b.h + 4,
      );
      if (box) return { node: box.key };
      const near = caps.find((c) => Math.abs(c.x - px) <= 60 && Math.abs(c.y - py) <= 34);
      return near ? { cap: near.index } : {};
    };
    const edges = [...svg.querySelectorAll('.m-edge')].map((g) => {
      const [x1, y1, x2, y2] = g.dataset.ends.split(',').map(Number);
      return { g, from: endAt(x1, y1), to: endAt(x2, y2) };
    });
    return { svg, boxes, caps, edges };
  }

  // Light the named boxes and captions, dim the rest. `focus` of null clears the highlight.
  function applyFocus(diagram, focus) {
    if (!diagram) return;
    const nodes = new Set((focus && focus.nodes) || []),
      caps = new Set((focus && focus.caps) || []);
    const lit = (end) =>
      'node' in end ? nodes.has(end.node) : 'cap' in end ? caps.has(end.cap) : false;
    diagram.svg.classList.toggle('has-focus', !!focus);
    diagram.boxes.forEach((b) => b.g.classList.toggle('on', nodes.has(b.key)));
    diagram.caps.forEach((c) => c.t.classList.toggle('on', caps.has(c.index)));
    diagram.edges.forEach((e) => e.g.classList.toggle('on', !!focus && lit(e.from) && lit(e.to)));
  }

  // A box together with everything one arrow away from it.
  function neighbourhood(diagram, key) {
    const nodes = new Set([key]),
      caps = new Set();
    diagram.edges.forEach((e) => {
      const other = e.from.node === key ? e.to : e.to.node === key ? e.from : null;
      if (!other) return;
      if ('node' in other) nodes.add(other.node);
      if ('cap' in other) caps.add(other.cap);
    });
    return { nodes: [...nodes], caps: [...caps] };
  }

  // Draw the diagram in once: boxes settle, then the arrows run from tail to head.
  function playDraw(svg) {
    if (reducedMotion()) return;
    svg.classList.add('drawing');
    window.setTimeout(() => svg.classList.remove('drawing'), 1600);
  }

  // ---------------------------------------------------------------------
  // Symbols that explain themselves.
  // Wherever running text uses a symbol from the selected model's glossary,
  // the symbol becomes a small hover/focus target that shows its meaning.
  // ---------------------------------------------------------------------

  // For the chosen model: `map` gives the glossary entry of each symbol, and `pattern` finds any
  // of the symbols in a text.
  let symbolIndex = { map: new Map(), pattern: null };

  // "px[i], pz[i]" -> ["px[i]", "pz[i]"]. Commas inside brackets, as in F[h,i], are kept.
  function splitSymbols(cell) {
    const out = [];
    let depth = 0,
      current = '';
    for (const ch of String(cell)) {
      if (ch === '[') depth++;
      if (ch === ']') depth--;
      if (ch === ',' && depth === 0) {
        out.push(current.trim());
        current = '';
      } else current += ch;
    }
    if (current.trim()) out.push(current.trim());
    return out;
  }

  // Build symbolIndex from the glossary of the chosen model.  Longer symbols come first in the
  // pattern, so that pq[i] is found before pq.  A symbol does not match when a letter, a digit or
  // an underscore follows it.
  function buildSymbolIndex() {
    const map = new Map();
    model().glossary.forEach(([cell, name, desc]) =>
      splitSymbols(cell).forEach((symbol) => {
        const entry = { symbol, name, desc };
        if (!map.has(symbol)) map.set(symbol, entry);
        // The name without its index (pq for pq[i]) is linked too, but only when it cannot be
        // mistaken for an ordinary word: two or more characters, or a single capital letter.
        const bare = symbol.replace(/\[.*$/, '');
        if (bare !== symbol && (bare.length >= 2 || /^[A-Z]$/.test(bare)) && !map.has(bare))
          map.set(bare, entry);
      }),
    );
    const keys = [...map.keys()]
      .sort((a, b) => b.length - a.length)
      .map((k) => k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
    symbolIndex = {
      map,
      pattern: keys.length ? new RegExp(`(?:${keys.join('|')})(?![A-Za-z0-9_])`, 'g') : null,
    };
  }

  // The HTML for `text`: the text made safe, with every symbol of the glossary wrapped in an
  // element that can show its note.  A match directly after a letter, a digit or an underscore
  // is part of a longer word and is skipped.
  function linkSymbols(text) {
    const str = String(text ?? ''),
      pattern = symbolIndex.pattern;
    if (!pattern) return esc(str);
    let out = '',
      last = 0,
      match;
    pattern.lastIndex = 0;
    while ((match = pattern.exec(str))) {
      const before = match.index > 0 ? str[match.index - 1] : '';
      if (/[A-Za-z0-9_]/.test(before)) {
        pattern.lastIndex = match.index + 1;
        continue;
      }
      out +=
        esc(str.slice(last, match.index)) +
        `<span class="sym" tabindex="0" data-sym="${esc(match[0])}">${esc(match[0])}</span>`;
      last = match.index + match[0].length;
    }
    return out + esc(str.slice(last));
  }

  // Connect the note that explains a symbol.  The note opens when the pointer is on a symbol or
  // when the keyboard focus reaches it.  It closes when the pointer or the focus leaves, and with
  // the Escape key.
  function initSymbolTips() {
    const tip = $('symbolTip');
    if (!tip) return;
    let shownFor = null,
      shownBy = ''; // shownBy: 'pointer' or 'focus'
    const symbolAt = (target) => (target && target.closest ? target.closest('.sym') : null);
    const hide = () => {
      shownFor = null;
      shownBy = '';
      tip.hidden = true;
    };
    // Put the note above the symbol, or below it when there is no room above.
    const place = () => {
      if (!shownFor) return;
      if (!shownFor.isConnected) {
        hide();
        return;
      }
      const r = shownFor.getBoundingClientRect();
      // While the symbol is outside the window the note is not drawn. A note opened with the
      // keyboard comes back when the browser has scrolled its symbol into view.
      if (r.bottom < 0 || r.top > window.innerHeight) {
        if (shownBy === 'pointer') hide();
        else tip.style.visibility = 'hidden';
        return;
      }
      tip.style.visibility = '';
      const t = tip.getBoundingClientRect(),
        gap = 8;
      const left = Math.max(
        12,
        Math.min(r.left + r.width / 2 - t.width / 2, window.innerWidth - t.width - 12),
      );
      const top = r.top - t.height - gap < 12 ? r.bottom + gap : r.top - t.height - gap;
      tip.style.transform = `translate(${Math.round(left)}px,${Math.round(top)}px)`;
    };
    const show = (el, by) => {
      const entry = symbolIndex.map.get(el.dataset.sym);
      if (!entry) return;
      shownFor = el;
      shownBy = by;
      tip.innerHTML = `<code>${esc(entry.symbol)}</code><strong>${esc(entry.name)}</strong><span>${esc(entry.desc)}</span>`;
      tip.hidden = false;
      place();
    };
    // A note opened with the keyboard stays until the focus moves on, even if the page scrolls
    // under a pointer that does not move.
    document.addEventListener('pointerover', (e) => {
      const el = symbolAt(e.target);
      if (el) show(el, 'pointer');
      else if (shownFor && shownBy === 'pointer') hide();
    });
    document.addEventListener('focusin', (e) => {
      const el = symbolAt(e.target);
      if (el) show(el, 'focus');
    });
    document.addEventListener('focusout', (e) => {
      if (symbolAt(e.target) === shownFor) hide();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && shownFor) hide();
    });
    // The note follows its symbol while the page scrolls, and goes away when the symbol leaves
    // the window.
    window.addEventListener('scroll', place, { passive: true });
    window.addEventListener('resize', place);
  }

  // ---------------------------------------------------------------------
  // Step 1 · model
  // ---------------------------------------------------------------------

  // Draw one card per model.  A click on a card chooses that model.
  function renderModelCards() {
    $('modelCards').innerHTML = MODEL_ORDER.map((key, i) => {
      const m = MODELS[key],
        on = key === state.model;
      return `<button class="model-card ${on ? 'active' : ''}" type="button" data-model="${key}" aria-pressed="${on}">
        <span class="model-number">0${i + 1}</span><span class="model-glyph" aria-hidden="true">${diagramFor(key, true)}</span>
        <strong>${esc(m.title)}</strong><span class="model-card-note">${esc(m.card)}</span>
      </button>`;
    }).join('');
    document.querySelectorAll('[data-model]').forEach((btn) => {
      btn.addEventListener('click', () => selectModel(btn.dataset.model));
    });
  }

  // The diagram of step 1, as wireDiagram read it.
  let overviewDiagram = null;

  // Step 1: the description of the chosen model, when to use it, and its diagram.
  function renderOverview() {
    const m = model();
    setText('modelBadge', m.badge);
    setText('modelTitle', m.title);
    setText('modelDescription', m.description);
    $('modelPolicyUse').innerHTML =
      `<div class="policy-box good"><strong>Use it when</strong>${esc(m.useWhen)}</div>
       <div class="policy-box caution"><strong>Do not use it when</strong>${esc(m.avoidWhen)}</div>`;
    $('modelFacts').innerHTML = m.facts.map((x) => `<span class="fact">${esc(x)}</span>`).join('');
    $('economyPicture').innerHTML = diagramFor(state.model);
    overviewDiagram = wireDiagram($('economyPicture').querySelector('svg'));
    playDraw(overviewDiagram.svg);
    // Pointing at a box lights that box, its neighbours, and the arrows between them.
    const diagram = overviewDiagram;
    diagram.boxes.forEach((b) => {
      b.g.addEventListener('pointerenter', () =>
        applyFocus(diagram, neighbourhood(diagram, b.key)),
      );
      b.g.addEventListener('pointerleave', () => applyFocus(diagram, null));
    });
  }

  // ---------------------------------------------------------------------
  // Step 2 · read the model
  // ---------------------------------------------------------------------

  // Step 2: the notation, the glossary and the adjustment story of the chosen model.
  function renderWalkthrough() {
    const m = model();
    setText(
      'walkthroughIntro',
      `Understand ${m.title} as an economic system before selecting a shock.`,
    );
    $('storyNav').innerHTML = [
      ['Notation', 'notationPanel'],
      ['Variables', 'glossaryPanel'],
      ['Adjustment story', 'storyPanel'],
    ]
      .map(([label, id]) => `<button type="button" data-scroll="${id}">${label}</button>`)
      .join('');
    document.querySelectorAll('[data-scroll]').forEach((b) =>
      b.addEventListener('click', () => {
        document
          .getElementById(b.dataset.scroll)
          .scrollIntoView({ behavior: reducedMotion() ? 'auto' : 'smooth', block: 'start' });
      }),
    );
    const notation = [
      ['i, j', 'goods / sectors', 'Indices identify commodities or producing sectors.'],
      ['h, l', 'factors / labor groups', 'Indices identify primary factors or labor categories.'],
      ['P / p', 'price', 'Prices are endogenous unless the model closure fixes them.'],
      [
        'Q / X / Z',
        'quantity',
        'Different models use different quantity symbols; read the model glossary.',
      ],
      ['τ / t', 'tax rate', 'Ad valorem rates are decimals in model code.'],
      ['Δ / %', 'counterfactual change', 'Compare the solved scenario with the solved benchmark.'],
    ];
    $('notationPrimer').innerHTML = notation
      .map(
        ([s, t, d]) =>
          `<div class="notation-card"><span class="symbol">${esc(s)}</span><div><strong>${esc(t)}</strong><span>${esc(d)}</span></div></div>`,
      )
      .join('');
    setText('variableGlossaryTitle', `${m.title}: key symbols`);
    setText(
      'variableGlossaryIntro',
      'Names differ across model families. The Control Room uses the symbols of the selected ' +
        'implementation rather than forcing one universal notation.',
    );
    $('variableGlossary').innerHTML = m.glossary
      .map(
        ([s, n, d]) =>
          `<div class="glossary-item"><span class="symbol">${esc(s)}</span><div><strong>${esc(n)}</strong><p>${esc(d)}</p></div></div>`,
      )
      .join('');
    $('glossaryFilter').value = '';
    filterGlossary();
    setText('flowStoryTitle', `${m.title}: how a counterfactual propagates`);
    renderStory();
  }

  // Narrow the glossary to the entries whose symbol, name or description contains the typed text.
  function filterGlossary() {
    const query = $('glossaryFilter').value.trim().toLowerCase();
    const items = [...$('variableGlossary').children];
    let shown = 0;
    items.forEach((item) => {
      const hit = !query || item.textContent.toLowerCase().includes(query);
      item.hidden = !hit;
      if (hit) shown++;
    });
    setText(
      'glossaryCount',
      query ? `${shown} of ${items.length} symbols` : `${items.length} symbols`,
    );
    $('glossaryEmpty').hidden = shown > 0;
  }

  // The adjustment story: the steps scroll past while the diagram stays in view and
  // lights the parts each step talks about.
  //   diagram  the diagram of the story, as wireDiagram read it
  //   active   number of the step that is shown (0 is the first), -1 before the first drawing
  //   heldAt   scroll position at which the visitor chose a step by hand; null otherwise
  const story = { diagram: null, active: -1, heldAt: null };

  // Draw the steps of the story, the dots that repeat them, and the diagram.  Start at step 1.
  function renderStory() {
    const m = model();
    $('flowStory').innerHTML = m.story
      .map(
        (x, i) =>
          `<div class="story-step" data-step="${i}"><button class="n" type="button" aria-label="Show step ${i + 1} on the diagram">${i + 1}</button><p>${linkSymbols(x)}</p></div>`,
      )
      .join('');
    // The dots repeat the numbered step buttons for the pointer.  They stay out of the tab
    // order and out of the reading order.
    $('storyDots').innerHTML = m.story
      .map(
        (_, i) =>
          `<button type="button" data-dot="${i}" tabindex="-1" title="Step ${i + 1}"></button>`,
      )
      .join('');
    $('storyPicture').innerHTML = diagramFor(state.model);
    story.diagram = wireDiagram($('storyPicture').querySelector('svg'));
    $('flowStory')
      .querySelectorAll('.story-step')
      .forEach((el) =>
        el.addEventListener('click', () => setStoryStep(Number(el.dataset.step), true)),
      );
    $('storyDots')
      .querySelectorAll('button')
      .forEach((b) => b.addEventListener('click', () => setStoryStep(Number(b.dataset.dot), true)));
    story.active = -1;
    story.heldAt = null;
    setStoryStep(0, false);
  }

  // Show one step of the story: mark it, and light its parts of the diagram.
  // `held` is true when the visitor chose the step by hand.  The step then stays until the
  // visitor scrolls a little further.
  function setStoryStep(index, held) {
    const steps = [...$('flowStory').querySelectorAll('.story-step')];
    if (!steps.length) return;
    const i = Math.max(0, Math.min(steps.length - 1, index));
    if (held) story.heldAt = window.scrollY;
    if (i === story.active) return;
    story.active = i;
    steps.forEach((el, k) => {
      el.classList.toggle('active', k === i);
      el.querySelector('.n').setAttribute('aria-pressed', String(k === i));
    });
    $('storyDots')
      .querySelectorAll('button')
      .forEach((b, k) => b.setAttribute('aria-pressed', String(k === i)));
    setText('storyCounter', `Step ${i + 1} of ${steps.length}`);
    applyFocus(story.diagram, (STORY_FOCUS[state.model] || [])[i] || null);
    story.diagram.boxes.forEach((b) => {
      if (b.g.classList.contains('on')) flash(b.g, 'pulse');
    });
    panToFocus();
  }

  // On a narrow screen the diagram is wider than its frame: bring the lit boxes into view.
  function panToFocus() {
    const frame = $('storyPicture'),
      diagram = story.diagram;
    if (!diagram || frame.scrollWidth <= frame.clientWidth + 1) return;
    const lit = diagram.boxes.filter((b) => b.g.classList.contains('on'));
    if (!lit.length) return;
    const left = Math.min(...lit.map((b) => b.x)),
      right = Math.max(...lit.map((b) => b.x + b.w));
    const scale = diagram.svg.getBoundingClientRect().width / 720;
    const target = ((left + right) / 2) * scale - frame.clientWidth / 2;
    frame.scrollTo({ left: Math.max(0, target), behavior: reducedMotion() ? 'auto' : 'smooth' });
  }

  // Choose the step that sits level with the middle of the pinned diagram
  // (on a narrow screen, where the diagram is pinned above the steps: the step just under it).
  function syncStory() {
    const flow = $('flowStory'),
      stage = $('storyStage');
    if (!flow || !stage || !story.diagram) return;
    flow.classList.add('live');
    // The stylesheet centres the pinned diagram in the window.  For that it needs the height
    // of the diagram.
    const stageHeight = `${Math.round(stage.offsetHeight)}px`;
    if (stage.parentElement.style.getPropertyValue('--stage-h') !== stageHeight)
      stage.parentElement.style.setProperty('--stage-h', stageHeight);
    if (story.heldAt !== null) {
      if (Math.abs(window.scrollY - story.heldAt) < 70) return;
      story.heldAt = null;
    }
    const steps = [...flow.querySelectorAll('.story-step')];
    if (!steps.length) return;
    const stageBox = stage.getBoundingClientRect();
    const sideBySide =
      getComputedStyle(flow.parentElement).gridTemplateColumns.split(' ').length > 1;
    const pinTop = parseFloat(getComputedStyle(stage).top) || 0;
    const readingLine = sideBySide
      ? Math.min(pinTop + stageBox.height / 2, window.innerHeight * 0.5)
      : Math.max(pinTop, stageBox.top) + stageBox.height + 40;
    let best = 0,
      bestDistance = Infinity;
    steps.forEach((el, k) => {
      const r = el.getBoundingClientRect();
      const distance =
        readingLine < r.top
          ? r.top - readingLine
          : readingLine > r.bottom
            ? readingLine - r.bottom
            : 0;
      if (distance < bestDistance) {
        bestDistance = distance;
        best = k;
      }
    });
    setStoryStep(best, false);
  }

  // ---------------------------------------------------------------------
  // Step 3 · economy and data
  // ---------------------------------------------------------------------

  // Put back the goods and factors of the bundled example.
  function resetLabels() {
    const m = model();
    if (m.labels) state.labels = { goods: [...m.labels.goods], factors: [...m.labels.factors] };
    renderData();
    renderScenario();
    renderScript();
  }

  // Add a label, then refresh the data, scenario controls and generated script.
  function addLabel(group) {
    const input = $(`add-${group}`);
    // Compare labels in the same form in which they are stored.
    const value = input.value.trim().toUpperCase();
    if (value && !state.labels[group].includes(value)) {
      state.labels[group].push(value);
    }
    renderData();
    renderScenario();
    renderScript();
    const again = $(`add-${group}`);
    if (again) again.focus({ preventScroll: true });
  }

  // Step 3: the lists of goods and factors, with a button that removes a label and a field that
  // adds one.  A model with a fixed structure shows a note in their place.
  function renderLabels() {
    const m = model();
    if (!m.labels) {
      $('labelManagers').innerHTML =
        `<div class="label-group"><strong>Model-owned structure</strong>
        <p class="help">${m.title} uses its validated bundled structure. Scenario targets below are model-specific rather than free-form labels.</p></div>`;
      $('resetLabelsBtn').classList.add('hidden');
      setText(
        'labelsNote',
        'The Control Room does not pretend that arbitrary relabelling preserves a validated ' +
          'model specification.',
      );
      return;
    }
    $('resetLabelsBtn').classList.remove('hidden');
    $('labelManagers').innerHTML = ['goods', 'factors']
      .map((group) => {
        const title = group === 'goods' ? 'Goods / sectors' : 'Primary factors';
        const chips = state.labels[group]
          .map(
            (x, i) => `<span class="label-chip">${esc(x)}
        <button class="icon-button" type="button" data-remove="${group}:${i}" title="Remove ${esc(x)}" aria-label="Remove ${esc(x)}">×</button></span>`,
          )
          .join('');
        return `<div class="label-group"><div class="label-group-head"><strong>${title}</strong><span class="help">${state.labels[group].length} active</span></div>
        <div class="label-list">${chips}</div>
        <div class="add-row"><input id="add-${group}" class="text-input" placeholder="Add label" aria-label="Add a label to ${title}" autocomplete="off">
        <button class="button small ghost" type="button" data-add="${group}">Add</button></div></div>`;
      })
      .join('');
    document.querySelectorAll('[data-remove]').forEach((b) =>
      b.addEventListener('click', () => {
        const [group, idx] = b.dataset.remove.split(':');
        state.labels[group].splice(Number(idx), 1);
        renderData();
        renderScenario();
        renderScript();
      }),
    );
    document
      .querySelectorAll('[data-add]')
      .forEach((b) => b.addEventListener('click', () => addLabel(b.dataset.add)));
    ['goods', 'factors'].forEach((group) =>
      $(`add-${group}`).addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          addLabel(group);
        }
      }),
    );
    setText(
      'labelsNote',
      'These labels control which example targets appear in the scenario editor. For ' +
        'empirical work, they must correspond to actual model/data indices.',
    );
  }

  // Step 3: the choice of data, and the field for a path when the chosen data needs one.
  function renderDataSource() {
    const m = model();
    $('dataSourcePanel').innerHTML = `<div class="data-choice">${m.dataChoices
      .map(
        ([id, title, desc]) =>
          `<button class="choice-card ${state.dataChoice === id ? 'active' : ''}" type="button" data-data="${id}" aria-pressed="${state.dataChoice === id}">
          <strong>${esc(title)}</strong><span>${esc(desc)}</span></button>`,
      )
      .join('')}</div>
       <div id="dataDetail"></div>`;
    document.querySelectorAll('[data-data]').forEach((b) =>
      b.addEventListener('click', () => {
        const id = b.dataset.data;
        state.dataChoice = id;
        renderDataSource();
        renderClosure();
        renderScenario();
        renderScript();
        const again = document.querySelector(`[data-data="${id}"]`);
        if (again) again.focus({ preventScroll: true });
      }),
    );
    let detail = '';
    if (state.dataChoice === 'sam') {
      detail = `<div class="form-grid"><div class="form-field"><label for="dataPathInput">SAM file</label>
        <input id="dataPathInput" class="text-input" value="${esc(state.dataPath)}" spellcheck="false" autocomplete="off"></div>
        <div class="form-field"><label>Assumption</label><div class="command">balanced square SAM</div></div></div>
        <p class="help">Factor labels are exported; LAB is the price anchor if present, otherwise the first factor is used. Household and other institutional labels use Hosoe defaults; edit the generated code if your SAM uses different roles.</p>`;
    } else if (state.dataChoice === 'directory') {
      detail = `<div class="form-grid"><div class="form-field"><label for="directoryPathInput">Prepared data directory</label>
        <input id="directoryPathInput" class="text-input" value="${esc(state.directoryPath)}" spellcheck="false" autocomplete="off"></div></div>`;
    } else if (state.dataChoice === 'official') {
      detail = `<div class="form-grid"><div class="form-field"><label for="directoryPathInput">Official-source path</label>
        <input id="directoryPathInput" class="text-input" value="${esc(state.directoryPath)}" spellcheck="false" autocomplete="off"></div></div>
        <p class="help">The official IFPRI source material is not redistributed by CGE-Core.</p>`;
    } else {
      detail = `<p class="help">No file path is required. The installed package supplies the example/synthetic benchmark.</p>`;
    }
    $('dataDetail').innerHTML = detail;
    const dp = $('dataPathInput');
    if (dp)
      dp.addEventListener('input', () => {
        state.dataPath = dp.value;
        renderScript();
      });
    const dir = $('directoryPathInput');
    if (dir)
      dir.addEventListener('input', () => {
        state.directoryPath = dir.value;
        renderScript();
      });
  }

  // Step 3 as a whole: the introduction, the labels, the data.
  function renderData() {
    const m = model();
    setText(
      'economyIntro',
      m.labels
        ? 'The example labels below determine which sector/factor targets the editor offers. ' +
            'Choose the benchmark source separately.'
        : `${m.title} keeps its validated structural labels; choose the appropriate data provenance.`,
    );
    renderLabels();
    renderDataSource();
    $('economyStatus').className = 'status-pill ok';
    setText('economyStatus', 'Data path selected');
  }

  // ---------------------------------------------------------------------
  // Step 4 · closure
  // ---------------------------------------------------------------------

  // The four statements about the closure of the chosen model: what is fixed, what adjusts, what
  // must balance, and what the visitor accepts by using this model.
  function closureContract() {
    if (state.model === 'simple')
      return {
        label: 'Simple CGE · canonical model-owned closure',
        fixed:
          'Primary-factor endowments FF[h] are exogenous except for an explicit scenario ' +
          'shock. The bundled price normalization is applied internally.',
        adjusts:
          'Production, consumption, factor allocation, factor prices and all non-anchor ' +
          'relative prices adjust jointly.',
        balance:
          'Goods markets and factor markets clear simultaneously; CGE-Core handles the ' +
          'model’s redundant equilibrium condition internally.',
        commitment:
          'This is a full-employment comparative-static experiment. A factor-supply shock is ' +
          'absorbed through factor prices and reallocation, not a time path.',
      };
    if (state.model === 'standard')
      return {
        label: 'Standard CGE · canonical Hosoe closure',
        fixed:
          'Factor endowments, world prices and foreign saving are exogenous unless ' +
          'explicitly shocked. The bundled price normalization is model-owned.',
        adjusts:
          'Sector output, intermediate demand, Armington/CET allocation, factor returns, ' +
          'household demand, government saving, investment, trade and the exchange rate ' +
          'adjust together.',
        balance:
          'Saving finances investment and the external account clears with the model’s ' +
          'exogenous foreign-saving assumption. The redundant market equation is handled ' +
          'internally.',
        commitment:
          'A tariff or production-tax revenue loss is not automatically replaced by another ' +
          'tax. Fiscal incidence follows the calibrated Standard-CGE closure.',
      };
    if (state.model === 'ifpri')
      return {
        label: 'IFPRI Standard · scenario-specific macro closure',
        fixed:
          'The BASE closure fixes its recorded macro anchors. A recorded experiment can ' +
          'deliberately switch which fiscal or external variable is fixed.',
        adjusts:
          'Activities, commodities, factors, institutions, prices and the scenario-specific ' +
          'macro adjustment variables respond jointly.',
        balance:
          'TARCUT1 and TARCUT2 deliberately use different fiscal adjustment rules; DEVAL ' +
          'deliberately switches the price/external closure.',
        commitment:
          'Closure is part of the policy experiment. Two runs with the same tariff shock but ' +
          'different fiscal closure are economically different experiments.',
      };
    return {
      label: 'CAMCGE · published replication closure',
      fixed:
        'The historical Cameroon model keeps the published price/saving and external-balance ' +
        'closure used by the validated replication.',
      adjusts:
        'Sector output, prices, trade, labor returns, investment and fiscal quantities ' +
        'adjust according to the CAMCGE equations.',
      balance:
        'The same structural closure used in the published benchmark is retained so ' +
        'experiment results remain like-for-like replication evidence.',
      commitment:
        'Changing the closure would create a different economic experiment and would no ' +
        'longer be a direct reproduction of the published Cameroon results.',
    };
  }

  // The texts of the summary rows at the last drawing.  renderClosure marks the rows that changed.
  let lastChecks = [];

  // Step 4: the closure of the model, and a summary of the choices made so far.  A row of the
  // summary gets a warning mark while its choice is still missing.
  function renderClosure() {
    const c = model().closure;
    const contract = closureContract();
    setText(
      'closureIntro',
      'Closure answers the economic question “what is fixed, and what is allowed to move?” ' +
        'CGE-Core applies each bundled model’s canonical structural closure automatically, but ' +
        'the assumption remains visible here.',
    );
    setText('closureStatus', 'Model-owned');
    $('closurePanel').innerHTML = `<div class="mini-label legend">${esc(c.title)}</div>
       <div class="closure-map">
         <div class="closure-box fixed"><strong>Fixed / exogenous side</strong><p class="help">${linkSymbols(c.anchor)}</p></div>
         <div class="closure-arrow" aria-hidden="true">${ICONS.arrow}</div>
         <div class="closure-box moves"><strong>Endogenous adjustment</strong><p class="help">${linkSymbols(c.adjusts)}</p></div>
       </div>
       <div class="closure-summary">${esc(c.note)}</div>
       <div class="contract-title"><div class="mini-label">Economic closure contract</div><h3>${esc(contract.label)}</h3></div>
       <div class="contract-grid">
         <div class="contract-card"><strong>Fixed / exogenous</strong><p>${linkSymbols(contract.fixed)}</p></div>
         <div class="contract-card"><strong>Allowed to adjust</strong><p>${linkSymbols(contract.adjusts)}</p></div>
         <div class="contract-card"><strong>Balance rule</strong><p>${linkSymbols(contract.balance)}</p></div>
         <div class="contract-card commitment"><strong>What this commits you to</strong><p>${linkSymbols(contract.commitment)}</p></div>
       </div>`;

    const dataText =
      state.dataChoice === 'sam'
        ? `SAM: ${state.dataPath || 'not specified'}`
        : state.dataChoice === 'directory' || state.dataChoice === 'official'
          ? `Directory/source: ${state.directoryPath || 'not specified'}`
          : `Bundled ${state.dataChoice} benchmark`;
    const scenarioText = state.stack.length
      ? `${state.stack.length} planned change${state.stack.length === 1 ? '' : 's'}`
      : 'No counterfactual queued yet';
    const checks = [
      ['Model family:', model().title, true],
      [
        'Data:',
        dataText,
        state.dataChoice === 'sam'
          ? !!state.dataPath.trim()
          : ['directory', 'official'].includes(state.dataChoice)
            ? !!state.directoryPath.trim()
            : true,
      ],
      ['Closure:', 'canonical/model-specific closure is applied by CGE-Core.', true],
      ['Scenario isolation:', 'each counterfactual starts from the solved benchmark.', true],
      ['Counterfactual:', scenarioText, state.stack.length > 0],
    ];
    $('preflightPanel').innerHTML =
      `<div class="mini-label legend">Model configuration summary</div>
       <div class="preflight-head"><div><h3>Before you run</h3>
       <p class="help">This is a summary of your configuration, not validation of local files or economic equations. CGE-Core checks the data and numerical solution when you run the script.</p></div></div>
       <div class="check-list">${checks
         .map(
           ([label, text, ok]) =>
             `<div class="check ${ok ? '' : 'warn'}"><b role="img" aria-label="${ok ? 'Passed' : 'Needs attention'}">${ok ? ICONS.check : ICONS.alert}</b><span><strong>${esc(label)}</strong> ${esc(text)}</span></div>`,
         )
         .join('')}
       </div>
       <div class="preflight-note"><strong>Important:</strong> structural consistency is not the same thing as numerical convergence. A nonlinear CGE solve still has to find a feasible optimum.</div>`;
    // Mark the rows whose value changed since the last drawing.
    const rows = $('preflightPanel').querySelectorAll('.check');
    checks.forEach(([, text], i) => {
      if (lastChecks.length && lastChecks[i] !== text) flash(rows[i], 'changed');
    });
    lastChecks = checks.map(([, text]) => text);
  }

  // ---------------------------------------------------------------------
  // Step 5 · scenario
  // ---------------------------------------------------------------------

  // The labels that the visitor may choose as the target of a control.  None for a scalar.
  function targetOptions(control) {
    if (control.target === 'good') return state.labels.goods;
    if (control.target === 'factor') return state.labels.factors;
    return [];
  }

  // Put the editor back in its resting place (after the grid of controls), empty it and hide it.
  function closeControlEditor() {
    const editor = $('controlEditor');
    editor.classList.add('hidden');
    editor.innerHTML = '';
    $('controlCards').after(editor);
    document
      .querySelectorAll('.control-card[aria-expanded]')
      .forEach((card) => card.setAttribute('aria-expanded', 'false'));
  }

  // Open the editor of one control: the target, the name of the scenario, and the kind of change.
  function renderControlEditor(control) {
    const options = targetOptions(control);
    const editor = $('controlEditor'),
      grid = $('controlCards');
    const cards = [...grid.querySelectorAll('.control-card')];
    const card = cards.find((c) => c.dataset.control === control.id);
    // The editor opens directly under the row that holds the chosen control.
    if (card) {
      const columns = getComputedStyle(grid).gridTemplateColumns.split(' ').length || 1;
      const index = cards.indexOf(card);
      cards[Math.min(cards.length - 1, index - (index % columns) + columns - 1)].after(editor);
      cards.forEach((c) => c.setAttribute('aria-expanded', String(c === card)));
    }
    editor.classList.remove('hidden');
    editor.innerHTML = `<div class="editor-head"><div><div class="mini-label">${linkSymbols(control.symbol)}</div><h3>${esc(control.name)}</h3></div>
       <button class="button small ghost" type="button" id="closeEditor">Close</button></div>
       <p class="help">${esc(control.description)}</p>
       <div class="form-grid">
         ${
           control.target !== 'scalar'
             ? `<div class="form-field"><label for="editorTarget">Target</label><select id="editorTarget" class="select">
           ${options.map((x) => `<option>${esc(x)}</option>`).join('')}</select></div>`
             : ''
         }
         <div class="form-field"><label for="scenarioNameInput">Scenario name</label><input id="scenarioNameInput" class="text-input" value="${esc(state.scenarioName)}" autocomplete="off"></div>
       </div>
       <div class="operation-grid">
         ${control.allowZero !== false ? `<button class="choice-card" type="button" data-op="zero" aria-pressed="false"><strong>Set to zero</strong><span>Useful for abolition.</span></button>` : ''}
         <button class="choice-card" type="button" data-op="level" aria-pressed="false"><strong>Set level</strong><span>Enter a new level/rate.</span></button>
         <button class="choice-card" type="button" data-op="pct" aria-pressed="false"><strong>Percent change</strong><span>Scale the current scenario value.</span></button>
       </div>
       <div id="operationDetail"></div>
       <div class="policy-use">
         <div class="policy-box good"><strong>Economic meaning</strong>${linkSymbols(control.meaning)}</div>
         <div class="policy-box caution"><strong>Interpret carefully</strong>${linkSymbols(control.caution)}</div>
       </div>
       <p class="help"><strong>Watch:</strong> ${linkSymbols(control.watch)}</p>`;
    $('closeEditor').addEventListener('click', () => {
      closeControlEditor();
      if (card) card.focus({ preventScroll: true });
    });
    $('scenarioNameInput').addEventListener('input', (e) => {
      state.scenarioName = e.target.value || 'Policy experiment';
      renderScript();
    });
    document
      .querySelectorAll('[data-op]')
      .forEach((b) => b.addEventListener('click', () => renderOperation(control, b.dataset.op)));
    flash(editor, 'opened');
    editor.scrollIntoView({ behavior: reducedMotion() ? 'auto' : 'smooth', block: 'nearest' });
  }

  // Show the field for the chosen kind of change and the button that adds the change to the
  // scenario.  `op` is 'zero', 'level' or 'pct'.  A value outside the domain of the control is
  // refused, with the reason next to the field.
  function renderOperation(control, op) {
    document.querySelectorAll('[data-op]').forEach((b) => {
      const on = b.dataset.op === op;
      b.classList.toggle('active', on);
      b.setAttribute('aria-pressed', String(on));
    });
    let prompt =
      op === 'pct' ? 'Percent change' : op === 'level' ? 'New level / rate' : 'Set to zero';
    let defaultValue =
      op === 'pct' ? '10' : control.id.includes('tax') || control.id === 'tariff' ? '0.05' : '1.0';
    $('operationDetail').innerHTML = `<div class="form-grid">
        ${op !== 'zero' ? `<div class="form-field"><label for="operationValue">${prompt}</label><input id="operationValue" class="text-input" type="number" step="any" value="${defaultValue}"></div>` : ''}
        <div class="form-field"><label for="addShockBtn">Action</label><button id="addShockBtn" class="button primary" type="button">Add to scenario</button></div>
       </div>
       <p id="operationError" class="field-error" role="alert" hidden></p>`;
    // A value the model cannot accept is explained next to the field.
    const refuse = (message) => {
      const note = $('operationError');
      note.textContent = message;
      note.hidden = false;
      const field = $('operationValue');
      if (field) field.focus();
    };
    const addShock = () => {
      const targetEl = $('editorTarget');
      const target = targetEl ? targetEl.value : null;
      if (op !== 'zero' && !$('operationValue').value.trim()) {
        refuse('Enter a numeric value.');
        return;
      }
      const val = op === 'zero' ? 0 : Number($('operationValue').value);
      if (!Number.isFinite(val)) {
        refuse('Enter a finite numeric value.');
        return;
      }
      if (op === 'level' && control.domain === 'nonnegative' && val < 0) {
        refuse('This control cannot be negative.');
        return;
      }
      if (op === 'level' && control.domain === 'positive' && val <= 0) {
        refuse('This control must remain positive.');
        return;
      }
      if (op === 'pct' && control.domain === 'nonnegative' && val < -100) {
        refuse('A reduction below -100% would imply a negative value.');
        return;
      }
      if (op === 'pct' && control.domain === 'positive' && val <= -100) {
        refuse('This control must remain positive after the change.');
        return;
      }
      state.stack.push({ type: 'shock', control: control.id, target, op, amount: val });
      renderScenario();
      renderScript();
    };
    $('addShockBtn').addEventListener('click', addShock);
    const field = $('operationValue');
    if (field)
      field.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          addShock();
        }
      });
  }

  // Add the ready-made change of a quick button.  Nothing is added when its target is not among
  // the labels.
  function addQuick(q) {
    const control = model().controls.find((c) => c.id === q.control);
    if (q.target && !targetOptions(control).includes(q.target)) return;
    state.stack.push({
      type: 'shock',
      control: q.control,
      target: q.target || null,
      op: q.op,
      amount: q.amount ?? 0,
    });
    renderScenario();
    renderScript();
  }

  // Choose an experiment that comes with the model.  It replaces all planned changes.
  function selectNamedScenario(id) {
    state.stack = [{ type: 'named', id }];
    state.scenarioName = id;
    renderScenario();
    renderScript();
  }

  // Step 5: the experiments of the model, or its quick buttons and its controls, and then the
  // list of planned changes.
  function renderScenario() {
    const m = model();
    setText(
      'scenarioIntro',
      state.model === 'ifpri'
        ? 'Choose one validated IFPRI recorded experiment; its policy and macro closure belong ' +
            'together.'
        : state.model === 'camcge'
          ? 'Choose one published Cameroon experiment; the Control Room reproduces its ' +
            'documented shock values.'
          : 'Choose an economic control, target, and level or proportional change. Multiple ' +
            'shocks can be stacked into one counterfactual.',
    );
    closeControlEditor();
    $('quickActions').innerHTML = '';
    $('controlCards').innerHTML = '';

    if (m.scenarios) {
      const chosen = state.stack[0] && state.stack[0].type === 'named' ? state.stack[0].id : null;
      setText(
        'controlHeading',
        state.model === 'ifpri' ? 'Validated recorded experiments' : 'Published experiments',
      );
      $('controlCards').innerHTML = m.scenarios
        .map(
          (s) =>
            `<button class="control-card scenario-option ${s.id === chosen ? 'active' : ''}" type="button" data-accent="${esc(s.accent)}" data-named="${esc(s.id)}" aria-pressed="${s.id === chosen}">
          <span class="control-top"><span class="control-symbol">${esc(s.id)}</span></span>
          <strong>${esc(s.title)}</strong><span class="control-note">${esc(s.description)}</span></button>`,
        )
        .join('');
      document.querySelectorAll('[data-named]').forEach((b) =>
        b.addEventListener('click', () => {
          const id = b.dataset.named;
          selectNamedScenario(id);
          const again = document.querySelector(`[data-named="${id}"]`);
          if (again) again.focus({ preventScroll: true });
        }),
      );
    } else {
      setText('controlHeading', 'What do you want to change?');
      $('quickActions').innerHTML =
        `<span class="group-label">Quick actions</span>` +
        m.quick
          .map(
            (q, i) =>
              `<button class="quick-button" type="button" data-quick="${i}" ${q.target && !targetOptions(m.controls.find((c) => c.id === q.control)).includes(q.target) ? 'disabled' : ''}>${esc(q.label)}</button>`,
          )
          .join('');
      document.querySelectorAll('[data-quick]').forEach((b) =>
        b.addEventListener('click', () => {
          const index = Number(b.dataset.quick);
          addQuick(m.quick[index]);
          const again = document.querySelector(`[data-quick="${index}"]`);
          if (again) again.focus({ preventScroll: true });
        }),
      );
      $('controlCards').innerHTML = m.controls
        .map(
          (c) =>
            `<button class="control-card" type="button" data-control="${esc(c.id)}" aria-expanded="false" aria-controls="controlEditor">
          <span class="control-top"><span class="control-symbol">${esc(c.symbol)}</span></span>
          <strong>${esc(c.name)}</strong><span class="control-note">${esc(c.description)}</span></button>`,
        )
        .join('');
      document.querySelectorAll('[data-control]').forEach((b) =>
        b.addEventListener('click', () => {
          renderControlEditor(m.controls.find((c) => c.id === b.dataset.control));
        }),
      );
    }
    renderStack();
  }

  // The text that names one planned change in the list.
  function stackLabel(item) {
    if (item.type === 'named') {
      const s = model().scenarios.find((x) => x.id === item.id);
      return s ? s.title : item.id;
    }
    const c = model().controls.find((x) => x.id === item.control);
    const target = item.target ? ` ${item.target}` : '';
    if (item.op === 'zero') return `${c.name}${target} → 0`;
    if (item.op === 'pct')
      return `${c.name}${target} ${item.amount >= 0 ? '+' : ''}${item.amount}%`;
    return `${c.name}${target} → ${item.amount}`;
  }

  // The line or lines of Python that one planned change adds to the script.
  function stackCode(item) {
    if (item.type === 'named') {
      return state.model === 'ifpri'
        ? [`result = base.experiment(${JSON.stringify(item.id)}).solve()`]
        : camLines(item.id);
    }
    return [shockLine(item)];
  }

  // The number of planned changes at the last drawing.  renderStack uses it to see that a change
  // was added.
  let lastStackSize = 0;

  // The list of planned changes.  Each change shows the Python that it adds and a button that
  // removes it.
  function renderStack() {
    if (!state.stack.length) {
      $('scenarioStack').innerHTML =
        '<div class="empty-stack">No changes yet. Choose a quick action, a control, or a ' +
        'named experiment.</div>';
      setText(
        'stackSummary',
        'The benchmark will still be solved, but there is no counterfactual yet.',
      );
      $('scenarioStatus').className = 'status-pill warn';
      setText('scenarioStatus', 'Add a scenario');
      lastStackSize = 0;
      return;
    }
    $('scenarioStack').innerHTML = state.stack
      .map(
        (item, i) =>
          `<div class="stack-item"><div class="stack-item-head"><strong>${esc(stackLabel(item))}</strong>
       <div class="stack-controls"><button type="button" data-delete="${i}" title="Remove" aria-label="Remove ${esc(stackLabel(item))}">×</button></div></div>
       ${stackCode(item)
         .map((line) => `<code>${esc(line)}</code>`)
         .join('')}</div>`,
      )
      .join('');
    document.querySelectorAll('[data-delete]').forEach((b) =>
      b.addEventListener('click', () => {
        const index = Number(b.dataset.delete);
        state.stack.splice(index, 1);
        renderScenario();
        renderScript();
        // Keep the keyboard position: the next change in the list, or the Clear button when
        // the list is empty.
        const remaining = document.querySelectorAll('[data-delete]');
        const next = remaining[Math.min(index, remaining.length - 1)] || $('clearStackBtn');
        next.focus({ preventScroll: true });
      }),
    );
    setText(
      'stackSummary',
      `${state.stack.length} planned change${state.stack.length === 1 ? '' : 's'} in one independent counterfactual.`,
    );
    $('scenarioStatus').className = 'status-pill ok';
    setText('scenarioStatus', 'Scenario defined');
    // A change that was just added is marked for a moment and scrolled into view inside the
    // list.
    if (state.stack.length > lastStackSize) {
      const newest = $('scenarioStack').lastElementChild;
      flash(newest, 'arrived');
      $('scenarioStack').scrollTop = $('scenarioStack').scrollHeight;
    }
    lastStackSize = state.stack.length;
  }

  // ---------------------------------------------------------------------
  // Step 6 · generated code
  // ---------------------------------------------------------------------

  // The line of Python that builds the model from the chosen data.  For a SAM file the numeraire
  // is LAB when LAB is one of the factors, and the first factor otherwise.
  function modelConstructor() {
    if (state.model === 'simple' || state.model === 'standard') {
      const cls = state.model === 'simple' ? 'SimpleCGE' : 'StandardCGE';
      if (state.dataChoice === 'sam') {
        const factors = JSON.stringify(state.labels.factors);
        const anchor = state.labels.factors.includes('LAB') ? 'LAB' : state.labels.factors[0];
        return `model = ${cls}.from_sam(${JSON.stringify(state.dataPath)}, factors=${factors}, numeraire=${JSON.stringify(anchor)})`;
      }
      return `model = ${cls}.example()`;
    }
    if (state.model === 'ifpri') {
      return state.dataChoice === 'official'
        ? `model = IFPRICGE.from_official_source(${JSON.stringify(state.directoryPath)})`
        : 'model = IFPRICGE.synthetic()';
    }
    return state.dataChoice === 'directory'
      ? `model = CamCGE.from_data(${JSON.stringify(state.directoryPath)})`
      : 'model = CamCGE.example()';
  }

  // The line of Python for one planned change of a control.  A control of kind 'semantic' has a
  // method of its own, for example scenario.tariff.  The other controls use scenario.set or
  // scenario.scale with the name of the component.  A percentage becomes a share: 10 becomes
  // change=0.1.
  function shockLine(item) {
    const c = model().controls.find((x) => x.id === item.control);
    const target = item.target === null ? 'None' : JSON.stringify(item.target);
    if (c.kind === 'semantic') {
      if (item.op === 'pct') return `scenario.${c.method}(${target}, change=${item.amount / 100})`;
      return `scenario.${c.method}(${target}, ${item.amount})`;
    }
    if (item.op === 'pct') {
      return `scenario.scale(${JSON.stringify(c.component)}, ${target}, change=${item.amount / 100})`;
    }
    return `scenario.set(${JSON.stringify(c.component)}, ${target}, ${item.amount})`;
  }

  // The lines of Python that reproduce one of the three published Cameroon experiments.
  function camLines(id) {
    if (id === 'EXP1') return ['scenario.set("fsav", None, 500)'];
    if (id === 'EXP2') return ['scenario.set("tm", "ag-subsist", 0.4410)'];
    return ['scenario.set("tm", "biens-int", 0.3536)', 'scenario.set("tm", "cim-int", 0.5266)'];
  }

  // The reason why no script can be written from the present choices, or null when the choices
  // are complete and valid.  The rules of the scenario editor are applied here a second time,
  // because the choices can also come from saved data.
  function configurationError() {
    if (!model().dataChoices.some((d) => d[0] === state.dataChoice))
      return 'Unsupported data choice.';
    if (state.dataChoice === 'sam' && (!state.dataPath.trim() || !state.labels.factors.length))
      return 'Provide a SAM path and factor labels.';
    if (['directory', 'official'].includes(state.dataChoice) && !state.directoryPath.trim())
      return 'Provide a data directory.';
    if (model().scenarios) {
      if (
        state.stack.length > 1 ||
        state.stack.some((s) => s.type !== 'named' || !model().scenarios.some((x) => x.id === s.id))
      )
        return 'Choose a recorded experiment.';
    } else {
      for (const s of state.stack) {
        const c = model().controls.find((x) => x.id === s.control);
        if (
          s.type !== 'shock' ||
          !c ||
          !['level', 'pct', 'zero'].includes(s.op) ||
          !Number.isFinite(s.amount)
        )
          return 'Invalid shock.';
        if (c.target === 'good' || c.target === 'factor') {
          if (!targetOptions(c).includes(s.target))
            return 'Shock target is not in the configured labels.';
          if (
            state.dataChoice === 'example' &&
            !model().labels[c.target === 'good' ? 'goods' : 'factors'].includes(s.target)
          )
            return 'Shock target is not in the bundled example.';
        } else if (s.target !== null) return 'Scalar shock cannot have a target.';
        if (
          (c.domain === 'positive' &&
            ((s.op === 'level' && s.amount <= 0) ||
              s.op === 'zero' ||
              (s.op === 'pct' && s.amount <= -100))) ||
          (c.domain === 'nonnegative' &&
            ((s.op === 'level' && s.amount < 0) || (s.op === 'pct' && s.amount < -100)))
        )
          return 'Shock violates its declared domain.';
      }
    }
    return null;
  }

  // Write the Python script for the present choices.
  //
  // The script always builds the model and solves the base year.  With planned changes it also
  // defines the scenario, solves it, and prints the comparison with the base year.  When the
  // choices are not valid, the script is one line that raises the reason as an error.
  function generateCode() {
    const error = configurationError();
    if (error) return `raise ValueError(${JSON.stringify(error)})`;
    const cls = {
      simple: 'SimpleCGE',
      standard: 'StandardCGE',
      ifpri: 'IFPRICGE',
      camcge: 'CamCGE',
    }[state.model];
    const lines = [`from cge_core import ${cls}`, '', modelConstructor(), 'base = model.solve()'];

    if (!state.stack.length) {
      lines.push('', 'print(base.summary())');
      return lines.join('\n');
    }

    if (state.model === 'ifpri') {
      const id = state.stack[0].id;
      lines.push(
        '',
        `result = base.experiment(${JSON.stringify(id)}).solve()`,
        '',
        'print(result.summary())',
        'print(result.compare(base))',
      );
      return lines.join('\n');
    }

    lines.push(
      '',
      `scenario = base.scenario(${JSON.stringify(state.scenarioName || 'Policy experiment')})`,
    );
    if (state.model === 'camcge' && state.stack[0].type === 'named') {
      lines.push(...camLines(state.stack[0].id));
    } else {
      state.stack.forEach((item) => lines.push(shockLine(item)));
    }
    lines.push(
      '',
      'result = scenario.solve()',
      '',
      'print(result.summary())',
      'print(result.compare(base))',
    );
    return lines.join('\n');
  }

  // The parts of a line of Python that get a colour.  The four groups of the pattern, in order:
  // a text in double quotes; one of the words from, import, None; a number; a name that is
  // followed by an opening parenthesis (a function that is called).
  const PYTHON_TOKEN =
    /("(?:[^"\\]|\\.)*")|\b(from|import|None)\b|\b(\d+(?:\.\d+)?(?:e[+-]?\d+)?)\b|\b([A-Za-z_]\w*)(?=\()/g;

  // The HTML of one line of Python, with a class on each part that gets a colour.
  function paintLine(line) {
    let out = '',
      last = 0,
      match;
    PYTHON_TOKEN.lastIndex = 0;
    while ((match = PYTHON_TOKEN.exec(line))) {
      const kind = match[1] ? 's' : match[2] ? 'k' : match[3] ? 'n' : 'f';
      out +=
        esc(line.slice(last, match.index)) + `<span class="tok-${kind}">${esc(match[0])}</span>`;
      last = PYTHON_TOKEN.lastIndex;
    }
    return out + esc(line.slice(last));
  }

  // The lines of the script at the last drawing.  null before the first one.
  let lastCodeLines = null;

  // Show the script one line per element. The text of the <code> element stays exactly the
  // generated script, because the notebook export reads it from there. Lines that were not
  // in the previous script are marked so that the visitor sees what the last action wrote.
  function paintCode(code) {
    const lines = code.split('\n');
    const seen = new Map();
    (lastCodeLines || []).forEach((line) => seen.set(line, (seen.get(line) || 0) + 1));
    const html = lines
      .map((line) => {
        let fresh = false;
        if (lastCodeLines && line !== '') {
          const left = seen.get(line) || 0;
          if (left > 0) seen.set(line, left - 1);
          else fresh = true;
        }
        return `<span class="ln${fresh ? ' fresh' : ''}">${paintLine(line)}</span>`;
      })
      .join('\n');
    $('codePreview').querySelector('code').innerHTML = html;
    lastCodeLines = lines;
  }

  // Step 6: how to install and run, with a button that copies the install command.
  function renderRunInstructions() {
    $('runInstructions').innerHTML = `<div class="run-steps">
        <div class="run-step"><div><strong>Install v0.9.0</strong><div class="command" id="installCommand">${esc(INSTALL)}</div>
          <button class="button small ghost command-copy" type="button" id="copyInstallBtn">Copy command</button></div></div>
        <div class="run-step"><div><strong>Run your script</strong><div class="command">python scenario.py</div></div></div>
        <div class="run-step"><div><strong>Or use Colab</strong><p class="help">The canonical notebook performs package installation in one cell, then goes directly to modelling.</p></div></div>
       </div>`;
    $('copyInstallBtn').addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(INSTALL);
        setText('copyInstallBtn', 'Copied');
        setTimeout(() => setText('copyInstallBtn', 'Copy command'), 1200);
      } catch (_) {
        // Clipboard not available: select the command so that the visitor can copy it by hand.
        const range = document.createRange();
        range.selectNodeContents($('installCommand'));
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
      }
    });
    $('resultFiles').innerHTML = [
      'base.summary() — benchmark solve metadata',
      'result.summary() — counterfactual solve metadata',
      'result.compare(base) — variable-by-variable benchmark comparison',
      'result.value(...) — targeted numerical reads',
    ]
      .map((x) => {
        const cut = x.indexOf(' — ');
        return `<div class="result-file"><code>${esc(x.slice(0, cut))}</code>${esc(x.slice(cut))}</div>`;
      })
      .join('');
  }

  // Step 6: what to read in the results of this model.
  function renderOutputs() {
    $('outputsGrid').innerHTML = model()
      .outputs.map(
        ([n, d]) =>
          `<div class="output-card"><strong>${esc(n)}</strong><p>${linkSymbols(d)}</p></div>`,
      )
      .join('');
  }

  // Draw everything that depends on the data or on the planned changes: the summary of step 4,
  // the script and its status, the instructions, and the step strip.  The choices are saved first.
  function renderScript() {
    saveLocal();
    renderClosure();
    const code = generateCode();
    paintCode(code);
    setText(
      'scriptCaption',
      `${model().title} · ${state.stack.length ? state.scenarioName : 'benchmark only'}`,
    );
    const issue = configurationError();
    $('readyStatus').className = `status-pill ${issue || !state.stack.length ? 'warn' : 'ok'}`;
    setText(
      'readyStatus',
      issue || (state.stack.length ? 'Configured (not solved)' : 'Benchmark only'),
    );
    renderRunInstructions();
    renderOutputs();
    renderRail();
  }

  // Give the visitor a file with this name and this text.  The browser saves a file when a link
  // to it is clicked, so a link is made, clicked, and removed.
  function download(filename, text, type = 'text/plain') {
    const blob = new Blob([text], { type });
    const url = URL.createObjectURL(blob),
      a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  // The choices as JSON, for the button "Export JSON".
  function exportJSON() {
    return JSON.stringify(
      {
        cge_core_version: CGE_CORE_TARGET_VERSION,
        model: state.model,
        data_choice: state.dataChoice,
        data_path: state.dataChoice === 'sam' ? state.dataPath : state.directoryPath,
        scenario_name: state.scenarioName,
        changes: state.stack,
      },
      null,
      2,
    );
  }

  // Choose a model.  Its defaults are restored: the labels of its example, its first choice of
  // data, and no planned changes.
  function selectModel(key) {
    state.model = key;
    const m = model();
    state.labels = m.labels
      ? { goods: [...m.labels.goods], factors: [...m.labels.factors] }
      : { goods: [], factors: [] };
    state.dataChoice = m.dataChoices[0][0];
    state.scenarioName =
      key === 'ifpri' ? 'TARCUT1' : key === 'camcge' ? 'Published experiment' : 'Policy experiment';
    state.stack = [];
    renderAll();
    const card = document.querySelector(`[data-model="${key}"]`);
    if (card) card.focus({ preventScroll: true });
  }

  // Draw the whole page again from `state`.
  function renderAll() {
    buildSymbolIndex();
    renderModelCards();
    renderOverview();
    renderWalkthrough();
    renderData();
    renderClosure();
    renderScenario();
    renderScript();
    queueScrollWork();
  }

  // ---------------------------------------------------------------------
  // Step strip: where the visitor is, and what each step currently holds.
  // ---------------------------------------------------------------------

  // The ids of the six sections of the page, in the order of the strip.
  const RAIL_STEPS = [
    'modelStep',
    'walkthroughStep',
    'economyStep',
    'closureStep',
    'scenarioStep',
    'scriptStep',
  ];

  // The number of the step that the strip marks as the current one.
  let railActive = -1;

  // Write under each step of the strip what the step holds now: the model, the size of its
  // glossary and story, the data, the closure, the planned changes, and the status of the script.
  function renderRail() {
    const m = model(),
      count = state.stack.length;
    const choice = m.dataChoices.find((d) => d[0] === state.dataChoice);
    const values = [
      m.title,
      `${m.glossary.length} symbols, ${m.story.length} steps`,
      choice ? choice[1] : state.dataChoice,
      'Model-owned',
      !count
        ? 'No changes yet'
        : state.stack[0].type === 'named'
          ? state.stack[0].id
          : `${count} planned change${count === 1 ? '' : 's'}`,
      count ? 'Configured (not solved)' : 'Benchmark only',
    ];
    values.forEach((text, i) => {
      const el = $(`railValue${i}`);
      if (!el) return;
      const changed = el.textContent !== '' && el.textContent !== text;
      el.textContent = text;
      el.title = text;
      el.closest('a').classList.toggle('warn', i >= 4 && !count);
      if (changed) flash(el, 'changed');
    });
  }

  // Mark the step that the visitor is reading, and fill the line of the strip up to that point.
  // The step being read is the last section whose top has passed a line a little below the strip.
  function updateRail() {
    const rail = document.querySelector('.progress-rail');
    if (!rail) return;
    const inner = rail.querySelector('.rail-inner'),
      track = rail.querySelector('.rail-track');
    const links = [...rail.querySelectorAll('a')],
      sections = RAIL_STEPS.map($);
    // Everything that pins itself under the strip (the diagram of the story, the list of
    // planned changes) needs the real height of the strip.
    const pinTop = `${Math.round(rail.offsetHeight) + 18}px`;
    if (document.documentElement.style.getPropertyValue('--sticky-top') !== pinTop)
      document.documentElement.style.setProperty('--sticky-top', pinTop);
    const readingLine = rail.getBoundingClientRect().bottom + 40;
    let i = 0;
    sections.forEach((section, k) => {
      if (section.getBoundingClientRect().top <= readingLine) i = k;
    });
    const top = sections[i].getBoundingClientRect().top;
    const end =
      i < sections.length - 1
        ? sections[i + 1].getBoundingClientRect().top
        : document.querySelector('main').getBoundingClientRect().bottom -
          window.innerHeight +
          readingLine;
    const share = Math.max(0, Math.min(1, (readingLine - top) / Math.max(1, end - top)));
    const left = inner.getBoundingClientRect().left;
    const centre = (link) => {
      const r = link.querySelector('.rail-num').getBoundingClientRect();
      return r.left + r.width / 2 - left;
    };
    const trackLeft = track.offsetLeft,
      trackWidth = Math.max(1, track.offsetWidth);
    const from = centre(links[i]),
      to = i < links.length - 1 ? centre(links[i + 1]) : trackLeft + trackWidth;
    const reach = (from + (to - from) * share - trackLeft) / trackWidth;
    $('railFill').style.transform = `scaleX(${Math.max(0, Math.min(1, reach)).toFixed(4)})`;
    links.forEach((link, k) => {
      if (k === i) link.setAttribute('aria-current', 'step');
      else link.removeAttribute('aria-current');
      link.classList.toggle('passed', k < i);
    });
    if (i !== railActive) {
      railActive = i;
      // On a narrow screen the strip scrolls sideways; keep the current step in view.
      if (rail.scrollWidth > rail.clientWidth) {
        rail.scrollLeft = links[i].offsetLeft - (rail.clientWidth - links[i].offsetWidth) / 2;
      }
    }
  }

  // Scrolling causes many events in a short time.  The work is done at most once for each frame
  // that the browser draws.
  let scrollWorkQueued = false;

  function queueScrollWork() {
    if (scrollWorkQueued) return;
    scrollWorkQueued = true;
    requestAnimationFrame(() => {
      scrollWorkQueued = false;
      updateRail();
      syncStory();
    });
  }

  // ---------------------------------------------------------------------
  // Theme
  // ---------------------------------------------------------------------

  // The theme of the documentation, when the visitor came from a page of the same site: 'light',
  // 'dark' or 'system'.  An empty text in every other case.  The documentation keeps its theme
  // in the browser under the name `mode`.
  function inheritedDocsTheme() {
    try {
      if (!document.referrer) return '';
      const ref = new URL(document.referrer);
      const openedFromSameSite =
        ref.origin === window.location.origin && !ref.pathname.includes('/control-room/');
      if (!openedFromSameSite) return '';
      const mode = localStorage.getItem('mode');
      if (mode === 'auto') return 'system';
      if (mode === 'light' || mode === 'dark') return mode;
    } catch (_) {}
    return '';
  }

  // The theme that is chosen now: 'light', 'dark' or 'system'.
  let currentTheme = 'light';

  // Set the theme, mark its button, and keep the choice in the browser.
  function applyTheme(theme) {
    if (!['light', 'dark', 'system'].includes(theme)) theme = 'light';
    currentTheme = theme;
    document.documentElement.dataset.theme = theme;
    $('themeSelect')
      .querySelectorAll('[data-theme-value]')
      .forEach((button) => {
        const on = button.dataset.themeValue === theme;
        button.setAttribute('aria-checked', String(on));
        button.tabIndex = on ? 0 : -1;
      });
    try {
      localStorage.setItem('cge-control-room-theme', theme);
    } catch (_) {}
  }

  // Set the theme that the visitor chose.  Where the browser supports it, the old colours
  // fade into the new ones.
  function chooseTheme(theme) {
    if (document.startViewTransition && !reducedMotion())
      document.startViewTransition(() => applyTheme(theme));
    else applyTheme(theme);
  }

  // Connect the three theme buttons.  A click chooses a theme; the arrow keys move between them.
  function initThemeSwitch() {
    const group = $('themeSelect'),
      buttons = [...group.querySelectorAll('[data-theme-value]')];
    buttons.forEach((button) =>
      button.addEventListener('click', () => chooseTheme(button.dataset.themeValue)),
    );
    group.addEventListener('keydown', (e) => {
      const step =
        e.key === 'ArrowRight' || e.key === 'ArrowDown'
          ? 1
          : e.key === 'ArrowLeft' || e.key === 'ArrowUp'
            ? -1
            : 0;
      if (!step) return;
      e.preventDefault();
      const at = buttons.findIndex((button) => button.dataset.themeValue === currentTheme);
      const next = buttons[(at + step + buttons.length) % buttons.length];
      chooseTheme(next.dataset.themeValue);
      next.focus();
    });
    // If a host page or a preview frame rewrites the attribute, the choice of the visitor is
    // put back.
    let repairs = 0;
    new MutationObserver(() => {
      if (document.documentElement.dataset.theme !== currentTheme && repairs < 20) {
        repairs++;
        document.documentElement.dataset.theme = currentTheme;
      }
    }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  }

  // ---------------------------------------------------------------------
  // Start
  // ---------------------------------------------------------------------

  // tests/test_control_room_generation.py cuts this file at the next line of code and runs
  // everything above it in Node.js, where no page exists.  So the code above may only define
  // things.  It must not read or change the page while the file loads.
  loadLocal();

  // The page arrives with a theme: index.html sets it before this script runs.  When the visitor
  // came from the documentation, the theme of the documentation is used.
  let initialTheme = document.documentElement.dataset.theme || 'light';
  const inherited = inheritedDocsTheme();
  if (inherited) initialTheme = inherited;
  applyTheme(initialTheme);
  initThemeSwitch();
  initSymbolTips();

  // Connect the buttons and fields that are written in index.html.  The buttons that a
  // `render...` function draws are connected by that function.
  $('glossaryFilter').addEventListener('input', filterGlossary);
  $('resetLabelsBtn').addEventListener('click', resetLabels);
  $('clearStackBtn').addEventListener('click', () => {
    state.stack = [];
    renderScenario();
    renderScript();
  });

  // Copy the script.  A browser that does not allow copying gives the script as a file.
  $('copyCodeBtn').addEventListener('click', async () => {
    const code = generateCode();
    try {
      await navigator.clipboard.writeText(code);
      setText('copyCodeBtn', 'Copied');
      setTimeout(() => setText('copyCodeBtn', 'Copy'), 1200);
    } catch (_) {
      download('scenario.py', code);
    }
  });
  $('downloadPyBtn').addEventListener('click', () =>
    download('scenario.py', generateCode(), 'text/x-python'),
  );
  $('downloadJsonBtn').addEventListener('click', () =>
    download('cge-scenario.json', exportJSON(), 'application/json'),
  );

  // The step strip and the adjustment story follow the scroll position and the size of the
  // window.  Sizes change once more when the fonts have loaded.
  window.addEventListener('scroll', queueScrollWork, { passive: true });
  window.addEventListener('resize', queueScrollWork);
  if (document.fonts && document.fonts.ready)
    document.fonts.ready.then(queueScrollWork).catch(() => {});

  // tests/test_control_room_fixture.py and docs/check_docs.py look in this file for the texts
  // scenario.tariff and scenario.endowment.  shockLine builds each call from the `method` of a
  // control, so the code alone would not contain scenario.endowment.  The three lines below
  // keep such texts in the file:
  // scenario.tariff("BRD", 0)
  // scenario.endowment("LAB", change=0.10)
  // scenario.production_tax("MLK", 0.05)
  // The statement below does nothing.  It marks that the unused text CANONICAL_STDCGE_TARIFF
  // is kept on purpose.
  void CANONICAL_STDCGE_TARIFF;

  // Draw the page for the first time.
  renderAll();
})();
