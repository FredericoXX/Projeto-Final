import { useRef, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from '../../i18n/useTranslation';
import { useCreateDocument, useDocuments } from './hooks';
import { LoadingState } from '../../components/feedback/LoadingState';
import { ErrorState } from '../../components/feedback/ErrorState';
import { EmptyState } from '../../components/feedback/EmptyState';
import { InlineError } from '../../components/feedback/InlineError';
import { Pagination } from '../../components/common/Pagination';
import { OfficialBadge } from '../../components/common/StatusBadge';
import { FormActions } from '../../components/forms/FormActions';
import { errorTranslationKey } from '../../api/errors';
import { formatDate, formatDateTime, safeHttpUrl } from '../../lib/format';
import { ACCESS_ROLES } from '../../types/documents';
import type { DocumentCreateRequest, DocumentFilters } from '../../types/documents';

const PAGE_SIZE = 20;

type TriState = 'all' | 'true' | 'false';

// '' = ainda por escolher. Para a API, a lista de papéis vazia significa toda a
// instituição; o formulário obriga a dizê-lo, em vez de o assumir por esquecimento.
type Audience = '' | 'institution' | 'roles';

function toBool(value: TriState): boolean | undefined {
  if (value === 'all') return undefined;
  return value === 'true';
}

// Separa as opções lado a lado, para não haver dúvida sobre a que texto pertence
// cada botão.
const OPTIONS_STYLE = {
  display: 'flex',
  flexWrap: 'wrap',
  gap: 'var(--space-2) var(--space-4)',
} as const;

// Valores padrão restaurados após Guardar e Novo / Cancelar. O chat usa
// official_only=true por omissão, por isso um documento novo nasce como
// fonte oficial para não ficar invisível por esquecimento (é sempre
// possível desmarcar).
const EMPTY_DOCUMENT_FORM = {
  title: '',
  description: '',
  language: '',
  source_url: '',
  official_source: true,
  audience: '' as Audience,
  access_roles: [] as string[],
  valid_from: '',
  valid_until: '',
};

export function DocumentsPage() {
  const { t, language } = useTranslation();
  const navigate = useNavigate();
  const [offset, setOffset] = useState(0);
  const [activeFilter, setActiveFilter] = useState<TriState>('all');
  const [officialFilter, setOfficialFilter] = useState<TriState>('all');
  const [languageFilter, setLanguageFilter] = useState('');
  const [creating, setCreating] = useState(false);

  const filters: DocumentFilters = {
    is_active: toBool(activeFilter),
    official_source: toBool(officialFilter),
    language: languageFilter.trim() || undefined,
  };

  const documentsQuery = useDocuments(filters, offset);
  const createMutation = useCreateDocument();

  const [form, setForm] = useState({ ...EMPTY_DOCUMENT_FORM });
  const [formError, setFormError] = useState<string | null>(null);
  const titleInputRef = useRef<HTMLInputElement>(null);

  function updateForm<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function resetForm() {
    setForm({ ...EMPTY_DOCUMENT_FORM });
    setFormError(null);
    createMutation.reset();
  }

  function buildPayload(): DocumentCreateRequest | null {
    if (!form.title.trim()) {
      setFormError(t('form.required'));
      return null;
    }
    if (form.source_url.trim() && !safeHttpUrl(form.source_url.trim())) {
      setFormError(t('form.invalidUrl'));
      return null;
    }
    if (form.valid_from && form.valid_until && form.valid_from > form.valid_until) {
      setFormError(t('form.invalidDateRange'));
      return null;
    }
    if (!form.audience) {
      setFormError(t('documents.audience.required'));
      return null;
    }
    if (form.audience === 'roles' && form.access_roles.length === 0) {
      setFormError(t('documents.audience.roleRequired'));
      return null;
    }
    const payload: DocumentCreateRequest = {
      title: form.title.trim(),
      official_source: form.official_source,
      access_roles: form.audience === 'roles' ? form.access_roles : [],
    };
    if (form.description.trim()) payload.description = form.description.trim();
    if (form.language.trim()) payload.language = form.language.trim();
    if (form.source_url.trim()) payload.source_url = form.source_url.trim();
    if (form.valid_from) payload.valid_from = form.valid_from;
    if (form.valid_until) payload.valid_until = form.valid_until;
    return payload;
  }

  // Guardar (submit; Enter no formulário executa-o): cria e navega para o
  // detalhe. A falha mantém os dados preenchidos.
  async function handleSave(event: FormEvent) {
    event.preventDefault();
    if (createMutation.isPending) return;
    setFormError(null);
    const payload = buildPayload();
    if (!payload) return;
    try {
      const created = await createMutation.mutateAsync(payload);
      navigate(`/admin/documents/${created.id}`);
    } catch (error) {
      setFormError(t(errorTranslationKey(error)));
    }
  }

  // Guardar e Novo: cria, mantém o formulário aberto, limpa os campos só
  // depois do sucesso e devolve o foco ao título.
  async function handleSaveAndNew() {
    if (createMutation.isPending) return;
    setFormError(null);
    const payload = buildPayload();
    if (!payload) return;
    try {
      await createMutation.mutateAsync(payload);
      resetForm();
      // O foco só pode voltar ao título depois do re-render que reativa
      // o fieldset (desativado durante a mutation).
      requestAnimationFrame(() => titleInputRef.current?.focus());
    } catch (error) {
      setFormError(t(errorTranslationKey(error)));
    }
  }

  // Cancelar: nunca chama a API; limpa tudo e fecha.
  function handleCancel() {
    resetForm();
    setCreating(false);
  }

  return (
    <div className="content-narrow">
      <div className="page-header">
        <h1>{t('documents.title')}</h1>
        <button type="button" className="btn btn-primary" onClick={() => setCreating((v) => !v)}>
          {t('documents.new')}
        </button>
      </div>

      {creating && (
        <form className="card stack" onSubmit={handleSave} style={{ marginBottom: '1.5rem' }}>
          <h2>{t('documents.create')}</h2>
          {/* fieldset disabled: TODO o formulário fica inerte durante a
              mutation, não apenas os botões. */}
          <fieldset className="form-fieldset form-grid" disabled={createMutation.isPending}>
            <div className="field field-full">
              <label className="field-label" htmlFor="doc-title">
                {t('documents.field.title')}
              </label>
              <input
                id="doc-title"
                ref={titleInputRef}
                className="input"
                required
                maxLength={255}
                value={form.title}
                onChange={(e) => updateForm('title', e.target.value)}
              />
            </div>
            <div className="field field-full">
              <label className="field-label" htmlFor="doc-description">
                {t('documents.field.description')}
              </label>
              <textarea
                id="doc-description"
                className="textarea"
                value={form.description}
                onChange={(e) => updateForm('description', e.target.value)}
              />
            </div>
            <div className="field">
              <label className="field-label" htmlFor="doc-language">
                {t('documents.field.language')}
              </label>
              <input
                id="doc-language"
                className="input"
                placeholder="pt"
                value={form.language}
                onChange={(e) => updateForm('language', e.target.value)}
              />
            </div>
            <div className="field">
              <label className="field-label" htmlFor="doc-url">
                {t('documents.field.sourceUrl')}
              </label>
              <input
                id="doc-url"
                className="input"
                type="url"
                value={form.source_url}
                onChange={(e) => updateForm('source_url', e.target.value)}
              />
            </div>
            <div className="field">
              <label className="field-label" htmlFor="doc-valid-from">
                {t('documents.field.validFrom')}
              </label>
              <input
                id="doc-valid-from"
                className="input"
                type="date"
                value={form.valid_from}
                onChange={(e) => updateForm('valid_from', e.target.value)}
              />
            </div>
            <div className="field">
              <label className="field-label" htmlFor="doc-valid-until">
                {t('documents.field.validUntil')}
              </label>
              <input
                id="doc-valid-until"
                className="input"
                type="date"
                value={form.valid_until}
                onChange={(e) => updateForm('valid_until', e.target.value)}
              />
            </div>
            <label className="checkbox-field field-full">
              <input
                type="checkbox"
                checked={form.official_source}
                onChange={(e) => updateForm('official_source', e.target.checked)}
              />
              {t('documents.field.official')}
            </label>
            <fieldset className="form-fieldset field-full">
              <legend className="field-label">{t('documents.audience.legend')}</legend>
              <div style={OPTIONS_STYLE}>
                {(['institution', 'roles'] as const).map((audience) => (
                  <label key={audience} className="checkbox-field">
                    <input
                      type="radio"
                      name="doc-audience"
                      checked={form.audience === audience}
                      onChange={() => updateForm('audience', audience)}
                    />
                    {t(`documents.audience.${audience}`)}
                  </label>
                ))}
              </div>
              {form.audience === 'roles' && (
                <div
                  role="group"
                  aria-label={t('documents.field.accessRoles')}
                  style={OPTIONS_STYLE}
                >
                  {ACCESS_ROLES.map((role) => (
                    <label key={role} className="checkbox-field">
                      <input
                        type="checkbox"
                        checked={form.access_roles.includes(role)}
                        onChange={(e) =>
                          updateForm(
                            'access_roles',
                            e.target.checked
                              ? [...form.access_roles, role]
                              : form.access_roles.filter((item) => item !== role),
                          )
                        }
                      />
                      {role}
                    </label>
                  ))}
                </div>
              )}
            </fieldset>
          </fieldset>
          {formError && <InlineError message={formError} />}
          <FormActions
            pending={createMutation.isPending}
            onSaveAndNew={handleSaveAndNew}
            onCancel={handleCancel}
          />
        </form>
      )}

      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <div className="form-grid">
          <div className="field">
            <label className="field-label" htmlFor="filter-active">
              {t('documents.filter.active')}
            </label>
            <select
              id="filter-active"
              className="select"
              value={activeFilter}
              onChange={(e) => {
                setActiveFilter(e.target.value as TriState);
                setOffset(0);
              }}
            >
              <option value="all">{t('documents.filter.all')}</option>
              <option value="true">{t('common.yes')}</option>
              <option value="false">{t('common.no')}</option>
            </select>
          </div>
          <div className="field">
            <label className="field-label" htmlFor="filter-official">
              {t('documents.filter.official')}
            </label>
            <select
              id="filter-official"
              className="select"
              value={officialFilter}
              onChange={(e) => {
                setOfficialFilter(e.target.value as TriState);
                setOffset(0);
              }}
            >
              <option value="all">{t('documents.filter.all')}</option>
              <option value="true">{t('common.yes')}</option>
              <option value="false">{t('common.no')}</option>
            </select>
          </div>
          <div className="field">
            <label className="field-label" htmlFor="filter-language">
              {t('documents.filter.language')}
            </label>
            <input
              id="filter-language"
              className="input"
              placeholder="pt"
              value={languageFilter}
              onChange={(e) => {
                setLanguageFilter(e.target.value);
                setOffset(0);
              }}
            />
          </div>
        </div>
      </div>

      {documentsQuery.isPending && <LoadingState />}
      {documentsQuery.isError && (
        <ErrorState error={documentsQuery.error} onRetry={() => documentsQuery.refetch()} />
      )}
      {documentsQuery.isSuccess &&
        (documentsQuery.data.items.length === 0 ? (
          <EmptyState message={t('documents.empty')} />
        ) : (
          <>
            <div className="list">
              {documentsQuery.data.items.map((document) => (
                <button
                  key={document.id}
                  type="button"
                  className="list-row"
                  onClick={() => navigate(`/admin/documents/${document.id}`)}
                >
                  <span className="list-row-main">
                    <span className="list-row-title">{document.title}</span>
                    <span className="list-row-meta">
                      <OfficialBadge official={document.official_source} />
                      <span>{document.language}</span>
                      {!document.is_active && (
                        <span className="badge badge--neutral">{t('common.no')}</span>
                      )}
                      {document.valid_until && (
                        <span>
                          {t('documents.field.validUntil')}:{' '}
                          {formatDate(document.valid_until, language)}
                        </span>
                      )}
                      <span>
                        {t('documents.field.updatedAt')}:{' '}
                        {formatDateTime(document.updated_at, language)}
                      </span>
                    </span>
                  </span>
                  <span aria-hidden="true">›</span>
                </button>
              ))}
            </div>
            <Pagination
              offset={offset}
              limit={PAGE_SIZE}
              total={documentsQuery.data.total}
              onChange={setOffset}
            />
          </>
        ))}
    </div>
  );
}
