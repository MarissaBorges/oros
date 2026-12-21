import { apiGet, apiPost, apiDelete } from './api-client.js';

export function mountGoogleConfig(container) {
  const section = document.createElement('section');
  section.className = 'panel corner-tick';
  section.innerHTML = `<h3>Google Workspace</h3><label>Conta Gmail <input type="email" autocomplete="email" data-account></label><button type="button" data-status>Verificar</button><button type="button" data-connect>Conectar</button><button type="button" data-disconnect>Desconectar</button><pre role="status" aria-live="polite"></pre>`;
  const account = section.querySelector('input');
  const status = section.querySelector('pre');
  const run = async (fn) => {
    if (!account.reportValidity() || !account.value) return;
    try { const result = await fn(account.value); status.textContent = JSON.stringify(result, null, 2); }
    catch (error) { status.textContent = error.data?.error === 'revocation_unconfirmed' ? 'Conta desconectada localmente. Confirme a revogação em https://myaccount.google.com/permissions' : error.message; }
  };
  section.querySelector('[data-status]').onclick = () => run((a) => apiGet(`/api/google/config?account=${encodeURIComponent(a)}`));
  section.querySelector('[data-connect]').onclick = () => run(async (a) => {
    const result = await apiPost('/api/google/connect', { account: a });
    const url = new URL(result.url);
    if (url.origin !== 'https://accounts.google.com') throw new Error('URL de autorização inválida');
    window.location.assign(url.href);
    return { status: 'Aguardando autorização' };
  });
  section.querySelector('[data-disconnect]').onclick = () => run((a) => apiDelete(`/api/google/config?account=${encodeURIComponent(a)}`));
  container.append(section);
}

export async function mountIntegrationSettings(container) {
  const section = document.createElement('section');
  section.className = 'panel';
  const status = document.createElement('p'); status.role = 'status'; section.append(status); container.append(section);
  try {
    const data = await apiGet('/api/accounts');
    if (!section.isConnected) return;
    const labels = {googleAccount:'Conta Google ativa',weatherLatitude:'Latitude',weatherLongitude:'Longitude',theNewsSender:'Remetente autorizado The News',techDropsSender:'Remetente autorizado TechDrops',technologyPublicSource:'Fonte tecnológica complementar',newsPublicSource:'Fonte editorial pública',newsWeightPreferences:'Preferências (%)',newsWeightContext:'Contexto (%)',newsWeightFreshness:'Atualidade (%)',newsWeightSource:'Procedência (%)',newsWeightNovelty:'Novidade (%)'};
    const inputs = {};
    status.textContent = 'Os pesos da curadoria devem somar 100%.';
    for (const [key, label] of Object.entries(labels)) {
      if (key === 'googleAccount' && container.querySelector('[data-account]')) {
        inputs[key] = container.querySelector('[data-account]');
        inputs[key].value = data.settings[key] || '';
        continue;
      }
      const wrapper = document.createElement('label'); wrapper.textContent = label;
      const input = document.createElement(key.endsWith('PublicSource') ? 'select' : 'input');
      if (key.endsWith('PublicSource')) {
        const options = key === 'technologyPublicSource' ? [['off','Desativada'],['hacker_news','Hacker News'],['github_releases','GitHub Releases — LangChain']] : [['bbc_news','BBC'],['agencia_brasil','Agência Brasil'],['agencia_brasil_economia','Agência Brasil — Economia']];
        for (const [value, text] of options) {
          const option = document.createElement('option'); option.value = value; option.textContent = text; input.append(option);
        }
      }
      if (key.startsWith('weather')) { input.type = 'number'; input.step = 'any'; input.min = key === 'weatherLatitude' ? '-90' : '-180'; input.max = key === 'weatherLatitude' ? '90' : '180'; }
      if (key.startsWith('newsWeight')) { input.type = 'number'; input.min = '0'; input.max = '100'; input.step = '1'; }
      input.value = data.settings[key] ?? ''; input.className = 'field'; wrapper.append(input); section.append(wrapper); inputs[key] = input;
    }
    const button = document.createElement('button'); button.type = 'button'; button.className = 'btn'; button.textContent = 'Salvar integrações'; section.append(button);
    button.onclick = async () => {
      try {
        const { apiPatch } = await import('./api-client.js');
        await apiPatch('/api/accounts', Object.fromEntries(Object.entries(inputs).map(([k,v]) => [k,v.value])));
        status.textContent = 'Configurações salvas';
      } catch (error) { status.textContent = error.message; }
    };
    for (const provider of data.providers) {
      const item = document.createElement('p'); item.textContent = `${provider.name}: ${provider.status || provider.auth || ''}. ${[provider.diagnostic, provider.limits, provider.availability ? 'Disponibilidade: '+provider.availability : '', provider.last_sync ? 'Última sincronização: '+provider.last_sync : '', provider.consumption ? 'Consumo OROS: '+JSON.stringify(provider.consumption) : ''].filter(Boolean).join(' ')}`; section.append(item);
    }
  } catch (error) { status.textContent = error.message; }
}
