// CGE-Core Control Room: the notebook for Google Colab.
//
// The page shows a Python script (app.js writes it).  This file turns that script into a
// Jupyter notebook.  The notebook has three cells: a title, the command that installs the
// release of CGE-Core, and the script.
//
// Two buttons use it.  "Download .ipynb" gives the visitor the notebook as a file.
// "Open Colab" does the same and opens Colab in a new tab, where the visitor uploads the file.
//
// The layout of this file is the one that the formatter Prettier gives with
//   prettier --single-quote --quote-props preserve --print-width 100
(() => {
  'use strict';

  // The wheel of the release.  The second cell of the notebook installs it.
  const WHEEL_URL =
    'https://github.com/miraflor/CGE-core/releases/download/v0.9.0/cge_core-0.9.0-py3-none-any.whl';

  // The page that the button "Open Colab" opens.
  const COLAB_HOME = 'https://colab.research.google.com/';

  // The element of the page with this id.
  const $ = (id) => document.getElementById(id);

  // The script as the page shows it now.  app.js keeps the text of this element equal to the
  // script that it generated.
  function currentCode() {
    const node = document.querySelector('#codePreview code');
    return node ? node.textContent : '';
  }

  // A text as the list of its lines.  Every line keeps its line break, except the last one.
  // The notebook format stores the text of a cell in this form.
  function sourceLines(text) {
    const lines = String(text).split('\n');
    return lines.map((line, index) => line + (index < lines.length - 1 ? '\n' : ''));
  }

  // A text reduced to lower-case letters, digits and hyphens, so that it can be part of a file
  // name.  An empty result becomes "experiment".
  function safeSlug(value) {
    return (
      String(value || 'experiment')
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-+|-+$/g, '') || 'experiment'
    );
  }

  // The file name of the notebook, made from the name of the model.
  function notebookFilename() {
    const model = $('modelTitle')?.textContent || 'cge';
    return `cge-core-${safeSlug(model)}-experiment.ipynb`;
  }

  // The notebook, as an object in the Jupyter format (nbformat 4.5): the three cells, and the
  // metadata that Colab and Jupyter read.  `cge_core` in the metadata records where the notebook
  // came from.
  function notebookObject() {
    const model = $('modelTitle')?.textContent || 'CGE model';
    const code = currentCode();

    return {
      cells: [
        {
          id: 'overview',
          cell_type: 'markdown',
          metadata: {},
          source: sourceLines(
            `# CGE-Core Control Room experiment\n\n` +
              `**Model:** ${model}\n\n` +
              `Generated from the CGE-Core v0.9.0 Control Room. ` +
              `Review the model, data choice, closure, and policy scenario before running.\n`,
          ),
        },
        {
          id: 'install',
          cell_type: 'code',
          execution_count: null,
          metadata: {},
          outputs: [],
          source: sourceLines(`%pip install -q "${WHEEL_URL}"\n`),
        },
        {
          id: 'experiment',
          cell_type: 'code',
          execution_count: null,
          metadata: {},
          outputs: [],
          source: sourceLines(code.endsWith('\n') ? code : `${code}\n`),
        },
      ],
      metadata: {
        colab: {
          name: notebookFilename(),
          provenance: [],
        },
        kernelspec: {
          display_name: 'Python 3',
          language: 'python',
          name: 'python3',
        },
        language_info: {
          name: 'python',
        },
        cge_core: {
          version: '0.9.0',
          generated_by: 'CGE-Core Control Room',
          source_page: window.location.href,
        },
      },
      nbformat: 4,
      nbformat_minor: 5,
    };
  }

  // Give the visitor a file with this name and this text.  The browser saves a file when a link
  // to it is clicked, so a link is made, clicked, and removed.
  function downloadText(filename, text, type) {
    const blob = new Blob([text], { type });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  // Give the visitor the notebook as a file.  Returns the file name.
  function downloadNotebook() {
    const filename = notebookFilename();
    downloadText(
      filename,
      JSON.stringify(notebookObject(), null, 2) + '\n',
      'application/x-ipynb+json',
    );
    return filename;
  }

  // Show a message under the two buttons.
  function setStatus(message) {
    const node = $('colabHandoffStatus');
    if (node) node.textContent = message;
  }

  // The button "Download .ipynb".  A page without this button is left alone (the "?." below).
  $('downloadNotebookBtn')?.addEventListener('click', () => {
    const filename = downloadNotebook();
    setStatus(
      `Downloaded ${filename}. It contains the release-wheel install cell and the current generated experiment.`,
    );
  });

  // The button "Open Colab".
  $('openColabBtn')?.addEventListener('click', () => {
    // Colab is opened while the click is being handled.  A window that opens later would be
    // blocked by the browser as an unwanted pop-up.  The notebook is downloaded in the same
    // action.
    window.open(COLAB_HOME, '_blank', 'noopener,noreferrer');
    const filename = downloadNotebook();

    // The script is also copied when the browser allows it.  A visitor who prefers an empty
    // Colab notebook can then paste the script there.
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(currentCode()).catch(() => {});
    }

    setStatus(
      `Downloaded ${filename} and opened Colab. In Colab choose File → Upload notebook and select the downloaded file. The Python was also copied to your clipboard when permitted.`,
    );
  });
})();
