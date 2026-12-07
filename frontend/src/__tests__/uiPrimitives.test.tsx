import { describe, it, expect } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { DataTable, type DataTableStatus } from '../components/ui/DataTable';
import { FormField } from '../components/ui/FormField';
import { Modal } from '../components/ui/Modal';

describe('DataTable', () => {
  const render = (status?: DataTableStatus) =>
    renderToStaticMarkup(
      <DataTable caption="Trilha" columns={['Data', 'Ação']} status={status}>
        <tr>
          <td>linha-1</td>
        </tr>
      </DataTable>,
    );

  it('renders headers with column scope and the body rows when ready', () => {
    const html = render();
    expect(html).toContain('<th scope="col"');
    expect(html).toContain('aria-label="Trilha"');
    expect(html).toContain('linha-1');
  });

  it('shows the empty message and hides the table when there are no rows', () => {
    const html = render({ kind: 'empty', message: 'Nada aqui.' });
    expect(html).toContain('Nada aqui.');
    expect(html).not.toContain('<table');
    expect(html).not.toContain('linha-1');
  });

  it('announces errors with role alert and hides the table', () => {
    const html = render({ kind: 'error', message: 'Falhou.' });
    expect(html).toContain('role="alert"');
    expect(html).toContain('Falhou.');
    expect(html).not.toContain('<table');
  });

  it('shows the loading status while the first response is pending', () => {
    const html = render({ kind: 'loading', label: 'Carregando trilha.' });
    expect(html).toContain('role="status"');
    expect(html).toContain('Carregando trilha.');
    expect(html).not.toContain('<table');
  });
});

describe('FormField', () => {
  it('links the label, the description and the error to the control', () => {
    const html = renderToStaticMarkup(
      <FormField label="Chave" description="Formato user_id:segredo" error="Formato inválido.">
        {(control) => <input {...control} />}
      </FormField>,
    );
    const id = /<label for="([^"]+)"/.exec(html)?.[1];
    expect(id).toBeTruthy();
    expect(html).toContain(`id="${id}"`);
    const describedBy = /aria-describedby="([^"]+)"/.exec(html)?.[1] ?? '';
    const tokens = describedBy.split(' ');
    expect(tokens).toHaveLength(2);
    expect(html).toContain(`id="${tokens[0]}"`);
    expect(html).toContain(`id="${tokens[1]}"`);
    expect(html).toContain('aria-invalid="true"');
    expect(html).toContain('role="alert"');
  });

  it('omits aria-describedby and aria-invalid when there is no help text or error', () => {
    const html = renderToStaticMarkup(
      <FormField label="Fonte">{(control) => <select {...control} />}</FormField>,
    );
    expect(html).not.toContain('aria-describedby');
    expect(html).not.toContain('aria-invalid');
  });
});

describe('Modal', () => {
  it('renders a named modal dialog when modal is enabled', () => {
    const html = renderToStaticMarkup(
      <Modal labelledBy="titulo" onClose={() => undefined}>
        <h2 id="titulo">Titulo</h2>
      </Modal>,
    );
    expect(html).toContain('role="dialog"');
    expect(html).toContain('aria-modal="true"');
    expect(html).toContain('aria-labelledby="titulo"');
  });

  it('renders a plain container without dialog semantics when modal is disabled', () => {
    const html = renderToStaticMarkup(
      <Modal modal={false} label="PDF" onClose={() => undefined}>
        conteudo
      </Modal>,
    );
    expect(html).not.toContain('role="dialog"');
    expect(html).not.toContain('aria-modal');
    expect(html).toContain('conteudo');
  });
});
