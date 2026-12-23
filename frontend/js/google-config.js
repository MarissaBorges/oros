import { apiGet, apiPost, apiPatch, apiDelete } from './api-client.js';

function notifyOros(title, detail = '', level = 'info', module = 'Integrações') {
  window.orosApp?.notifyUser?.({ title, detail, level, module });
}

export function mountGoogleConfig(container) {
  const section = document.createElement('section');
  section.className = 'panel corner-tick google-workspace-config';
  section.innerHTML = `<header class="panel-head"><div><h3 class="panel-title">Google Workspace</h3><p class="panel-sub">Configure a conta e conecte Gmail e Calendar com permissões explícitas.</p></div></header><div class="google-workspace-form"><label class="google-workspace-field">Conta Google<input class="field" type="email" autocomplete="email" data-account></label><fieldset class="google-workspace-scopes"><legend>Permissões solicitadas</legend><div class="google-workspace-scope-grid"><label class="google-workspace-scope"><input type="checkbox" data-service="gmail" checked><span><strong>Gmail</strong><small>Leitura</small></span></label><label class="google-workspace-scope"><input type="checkbox" data-service="gmail_write"><span><strong>Gmail</strong><small>Envio, resposta, leitura/arquivamento e lixeira autorizados</small></span></label><label class="google-workspace-scope"><input type="checkbox" data-service="calendar" checked><span><strong>Calendar</strong><small>Leitura</small></span></label><label class="google-workspace-scope"><input type="checkbox" data-service="calendar_write"><span><strong>Calendar</strong><small>Gestão de eventos</small></span></label></div></fieldset><div class="google-workspace-actions"><button type="button" class="btn btn-sm btn-ghost" data-status>Verificar</button><button type="button" class="btn btn-sm btn-primary" data-connect>Conectar</button><button type="button" class="btn btn-sm btn-danger" data-disconnect>Desconectar</button></div></div>`;
  const account = section.querySelector('input');
  for (const [child, parent] of [['gmail_write','gmail'],['calendar_write','calendar']]) {
    const dependent = section.querySelector(`[data-service="${child}"]`);
    const base = section.querySelector(`[data-service="${parent}"]`);
    dependent.addEventListener('change', () => { if (dependent.checked) base.checked = true; });
    base.addEventListener('change', () => { if (!base.checked) dependent.checked = false; });
  }
  const run = async (fn, successTitle) => {
    if (!account.reportValidity() || !account.value) return;
    try {
      const result = await fn(account.value);
      if (result && result.status !== 'Aguardando autorização') {
        const services = result.services ? Object.entries(result.services).map(([k, v]) => `${k}: ${v}`).join(' · ') : '';
        notifyOros(successTitle, result.diagnostic ? `${result.status || ''} · ${services || result.diagnostic}`.trim() : services || result.status || 'Concluído', result.status === 'available' ? 'success' : 'info', 'Google Workspace');
      }
    } catch (error) {
      const messages = {credentials_missing:'Configure e salve o OAuth Client ID e o Client Secret em Integrações antes de conectar.',redirect_not_authorized:'O endereço local de retorno OAuth não está autorizado.',invalid_service_selection:'Selecione ao menos Gmail ou Calendar.',credential_store_unavailable:'O armazenamento seguro de credenciais está indisponível.',google_configuration_unavailable:'O OROS não conseguiu carregar a configuração Google. Verifique o log do servidor.'};
      const detail = error.data?.error === 'revocation_unconfirmed' ? 'Conta desconectada localmente. Confirme a revogação em https://myaccount.google.com/permissions' : messages[error.data?.error] || error.message;
      notifyOros('Google Workspace', detail, error.data?.error === 'revocation_unconfirmed' ? 'warning' : 'danger', 'Google Workspace');
    }
  };
  section.querySelector('[data-status]').onclick = () => run((a) => apiGet(`/api/google/config?account=${encodeURIComponent(a)}`), 'Status Google Workspace');
  section.querySelector('[data-connect]').onclick = () => run(async (a) => {
    const services = [...section.querySelectorAll('[data-service]:checked')].map((input) => input.dataset.service);
    if (!services.some((service) => service === 'gmail' || service === 'calendar')) throw new Error('Selecione Gmail ou Calendar.');
    const result = await apiPost('/api/google/connect', { account: a, services });
    const url = new URL(result.url);
    if (url.origin !== 'https://accounts.google.com') throw new Error('URL de autorização inválida');
    window.location.assign(url.href);
    return { status: 'Aguardando autorização' };
  }, 'Conectando Google Workspace');
  section.querySelector('[data-disconnect]').onclick = () => run((a) => apiDelete(`/api/google/config?account=${encodeURIComponent(a)}`), 'Conta desconectada');
  container.append(section);
}

export async function mountIntegrationSettings(container) {
  const section = document.createElement('section');
  section.className = 'panel integration-settings-card';
  container.append(section);
  try {
    const data = await apiGet('/api/accounts');
    if (!section.isConnected) return;
    const labels = {googleAccount:'Conta Google ativa (OROS_GOOGLE_ACCOUNT)',googleClientId:'Google OAuth Client ID (OROS_GOOGLE_CLIENT_ID)',googleClientSecret:'Google OAuth Client Secret (OROS_GOOGLE_CLIENT_SECRET)',weatherCity:'Cidade',weatherCountry:'País',weatherLatitude:'Latitude (opcional; tem prioridade)',weatherLongitude:'Longitude (opcional; tem prioridade)',weatherTimezone:'Fuso horário IANA ou auto',weatherUnits:'Unidade de temperatura',theNewsSender:'Remetente autorizado The News',techDropsSender:'Remetente autorizado TechDrops',aiDropsSender:'Remetente autorizado AI Drops',technologyPublicSource:'Fonte tecnológica complementar',newsPublicSource:'Fonte editorial pública',newsWeightPreferences:'Preferências (%)',newsWeightContext:'Contexto (%)',newsWeightFreshness:'Atualidade (%)',newsWeightSource:'Procedência (%)',newsWeightNovelty:'Novidade (%)'};
    const inputs = {}; const initialValues = {};
    const hint = document.createElement('p'); hint.className = 'panel-sub'; hint.textContent = 'Os pesos da curadoria devem somar 100%.'; section.append(hint);
    const fields = document.createElement('div'); fields.className = 'integration-settings-grid'; section.append(fields);
    for (const [key, label] of Object.entries(labels)) {
      if (key === 'googleAccount' && container.querySelector('[data-account]')) {
        inputs[key] = container.querySelector('[data-account]');
        inputs[key].value = data.settings[key] || '';
        initialValues[key] = inputs[key].value;
        continue;
      }
      const wrapper = document.createElement('label'); wrapper.className = 'integration-setting-field'; wrapper.textContent = label;
      const input = document.createElement(key.endsWith('PublicSource') || key === 'weatherUnits' ? 'select' : 'input');
      if (key === 'googleClientId' || key === 'googleClientSecret') {
        input.type = key === 'googleClientSecret' ? 'password' : 'text';
        input.autocomplete = 'new-password';
        input.placeholder = data.google_oauth?.[key] ? 'Configurado. Digite um novo valor para substituir.' : 'Não configurado';
      }
      if (key === 'weatherUnits') for (const [value, text] of [['metric','Celsius'],['imperial','Fahrenheit']]) { const option = document.createElement('option'); option.value = value; option.textContent = text; input.append(option); }
      if (key.endsWith('PublicSource')) {
        const options = key === 'technologyPublicSource' ? [['off','Desativada'],['hacker_news','Hacker News'],['github_releases','GitHub Releases — LangChain']] : [['bbc_news','BBC'],['agencia_brasil','Agência Brasil'],['agencia_brasil_economia','Agência Brasil — Economia']];
        for (const [value, text] of options) {
          const option = document.createElement('option'); option.value = value; option.textContent = text; input.append(option);
        }
      }
      if (key === 'weatherLatitude' || key === 'weatherLongitude') { input.type = 'number'; input.step = 'any'; input.min = key === 'weatherLatitude' ? '-90' : '-180'; input.max = key === 'weatherLatitude' ? '90' : '180'; }
      if (key.startsWith('newsWeight')) { input.type = 'number'; input.min = '0'; input.max = '100'; input.step = '1'; }
      input.value = data.settings[key] ?? ''; input.className = 'field'; wrapper.append(input); fields.append(wrapper); inputs[key] = input; initialValues[key] = input.value;
    }
    const actions = document.createElement('div'); actions.className = 'integration-settings-actions'; section.append(actions);
    const button = document.createElement('button'); button.type = 'button'; button.className = 'btn btn-primary'; button.textContent = 'Salvar integrações'; actions.append(button);
    button.onclick = async () => {
      button.disabled = true;
      try {
        const values = Object.fromEntries(Object.entries(inputs).filter(([key,input]) => input.value !== initialValues[key]).map(([key,input]) => [key,input.value]));
        for (const key of ['googleClientId','googleClientSecret']) if (!values[key]) delete values[key];
        if (!Object.keys(values).length) { notifyOros('Nenhuma alteração para salvar', '', 'info', 'Integrações'); return; }
        await apiPatch('/api/accounts', values);
        for (const key of ['googleClientId','googleClientSecret']) {
          if (values[key]) inputs[key].placeholder = 'Configurado. Digite um novo valor para substituir.';
          inputs[key].value = '';
        }
        for (const [key,input] of Object.entries(inputs)) initialValues[key] = input.value;
        notifyOros('Configurações salvas', 'Integrações atualizadas com sucesso.', 'success', 'Integrações');
      } catch (error) {
        const field = error.data?.field;
        const fieldName = field === 'newsWeights' ? 'pesos da curadoria' : field ? labels[field] || field : '';
        notifyOros('Falha ao salvar integrações', `${fieldName ? `(${fieldName}) ` : ''}${error.data?.error || error.message || 'erro inesperado'}`, 'danger', 'Integrações');
      } finally { button.disabled = false; }
    };
    const providers = document.createElement('div'); providers.className = 'integration-provider-list';
    const providerHeading = document.createElement('h4'); providerHeading.className = 'integration-provider-heading'; providerHeading.textContent = 'Estado das integrações'; providers.append(providerHeading); section.append(providers);
    for (const provider of data.providers) {
      const item = document.createElement('article'); item.className = 'integration-provider-item';
      const name = document.createElement('strong'); name.textContent = provider.name;
      const state = document.createElement('span'); state.className = 'badge'; state.textContent = provider.status || provider.auth || 'não verificado';
      const details = document.createElement('p'); details.textContent = [provider.diagnostic, provider.limits, provider.availability ? 'Disponibilidade: '+provider.availability : '', provider.last_sync ? 'Última sincronização: '+provider.last_sync : '', provider.consumption ? 'Consumo OROS: '+JSON.stringify(provider.consumption) : ''].filter(Boolean).join(' ');
      item.append(name,state,details); providers.append(item);
    }
  } catch (error) { notifyOros('Falha ao carregar integrações', error.message, 'danger', 'Integrações'); }
}
