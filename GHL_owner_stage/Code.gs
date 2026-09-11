/**
 * Webhook GHL -> Google Sheets -> actualización de etapa.
 *
 * Propiedades de script requeridas:
 *   SPREADSHEET_ID, GHL_TOKEN, WEBHOOK_SECRET
 * Opcional:
 *   SHEET_NAME (por defecto: Registros)
 */

const GHL_API_BASE = 'https://services.leadconnectorhq.com';

function doGet() {
  return jsonResponse_({ ok: true, service: 'ghl-owner-stage' });
}

function doPost(e) {
  try {
    const props = PropertiesService.getScriptProperties();
    const expectedSecret = props.getProperty('WEBHOOK_SECRET');
    const receivedSecret = (e && e.parameter && e.parameter.key) || '';

    if (!expectedSecret || receivedSecret !== expectedSecret) {
      return jsonResponse_({ ok: false, error: 'No autorizado' });
    }

    const payload = parsePayload_(e);
    const opportunity = normalizeOpportunity_(payload);

    if (!opportunity.id) throw new Error('Falta opportunityId/id en el webhook');
    if (!opportunity.assignedTo) throw new Error('Falta assignedTo/ownerId en el webhook');

    const mapping = findOwnerMapping_(opportunity.assignedTo, props);
    if (!mapping) {
      return jsonResponse_({
        ok: true,
        changed: false,
        reason: 'OWNER_NO_CONFIGURADO',
        assignedTo: opportunity.assignedTo
      });
    }

    if (mapping.elegible && mapping.elegible !== 'SI') {
      return jsonResponse_({ ok: true, changed: false, reason: 'OWNER_NO_ELEGIBLE' });
    }

    if (!mapping.pipelineStageId) {
      throw new Error('El owner existe, pero no tiene pipeline_stage_id');
    }

    if (mapping.pipelineId && opportunity.pipelineId && mapping.pipelineId !== opportunity.pipelineId) {
      return jsonResponse_({
        ok: true,
        changed: false,
        reason: 'PIPELINE_NO_COINCIDE',
        expectedPipelineId: mapping.pipelineId,
        receivedPipelineId: opportunity.pipelineId
      });
    }

    if (opportunity.pipelineStageId === mapping.pipelineStageId) {
      return jsonResponse_({ ok: true, changed: false, reason: 'ETAPA_YA_CORRECTA' });
    }

    // La API v3 documenta estos campos como requeridos para actualizar.
    const required = ['pipelineId', 'name', 'status'];
    const missing = required.filter(function (key) { return !opportunity[key]; });
    if (missing.length) {
      throw new Error('Faltan campos del webhook: ' + missing.join(', '));
    }

    const body = {
      pipelineId: opportunity.pipelineId,
      name: opportunity.name,
      pipelineStageId: mapping.pipelineStageId,
      status: opportunity.status,
      assignedTo: opportunity.assignedTo
    };
    if (opportunity.monetaryValue !== null) body.monetaryValue = opportunity.monetaryValue;

    const token = props.getProperty('GHL_TOKEN');
    if (!token) throw new Error('Falta la propiedad de script GHL_TOKEN');

    const response = UrlFetchApp.fetch(
      GHL_API_BASE + '/opportunities/' + encodeURIComponent(opportunity.id),
      {
        method: 'put',
        contentType: 'application/json',
        headers: {
          Accept: 'application/json',
          Version: 'v3',
          Authorization: 'Bearer ' + token
        },
        payload: JSON.stringify(body),
        muteHttpExceptions: true
      }
    );

    const statusCode = response.getResponseCode();
    const responseText = response.getContentText();
    if (statusCode < 200 || statusCode >= 300) {
      throw new Error('GHL respondió ' + statusCode + ': ' + responseText);
    }

    console.log(JSON.stringify({
      opportunityId: opportunity.id,
      assignedTo: opportunity.assignedTo,
      oldStageId: opportunity.pipelineStageId,
      newStageId: mapping.pipelineStageId
    }));

    return jsonResponse_({
      ok: true,
      changed: true,
      opportunityId: opportunity.id,
      pipelineStageId: mapping.pipelineStageId
    });
  } catch (error) {
    console.error(error.stack || error);
    return jsonResponse_({ ok: false, error: String(error.message || error) });
  }
}

function parsePayload_(e) {
  if (!e || !e.postData || !e.postData.contents) {
    throw new Error('Webhook sin cuerpo JSON');
  }
  try {
    return JSON.parse(e.postData.contents);
  } catch (error) {
    throw new Error('El cuerpo del webhook no es JSON válido');
  }
}

function normalizeOpportunity_(payload) {
  const source = payload.opportunity || payload.data || payload;
  return {
    id: first_(source.id, source.opportunityId, payload.opportunityId),
    assignedTo: first_(source.assignedTo, source.ownerId, source.owner_id, payload.assignedTo),
    pipelineId: first_(source.pipelineId, source.pipeline_id, payload.pipelineId),
    pipelineStageId: first_(source.pipelineStageId, source.pipeline_stage_id, payload.pipelineStageId),
    name: first_(source.name, source.opportunityName, payload.opportunityName),
    status: first_(source.status, payload.status, 'open'),
    monetaryValue: numberOrNull_(first_(source.monetaryValue, source.monetary_value, payload.monetaryValue))
  };
}

function findOwnerMapping_(ownerId, props) {
  const spreadsheetId = props.getProperty('SPREADSHEET_ID');
  const sheetName = props.getProperty('SHEET_NAME') || 'Registros';
  if (!spreadsheetId) throw new Error('Falta la propiedad de script SPREADSHEET_ID');

  const sheet = SpreadsheetApp.openById(spreadsheetId).getSheetByName(sheetName);
  if (!sheet) throw new Error('No existe la pestaña ' + sheetName);

  const values = sheet.getDataRange().getDisplayValues();
  if (values.length < 2) return null;

  const headers = values[0].map(normalizeHeader_);
  const indexes = {
    owner: headers.indexOf('ghl_user_id'),
    eligible: headers.indexOf('elegible'),
    pipeline: headers.indexOf('pipeline_id'),
    stage: headers.indexOf('pipeline_stage_id')
  };

  if (indexes.owner < 0 || indexes.stage < 0) {
    throw new Error('La hoja requiere las columnas ghl_user_id y pipeline_stage_id');
  }

  for (let row = 1; row < values.length; row++) {
    if (String(values[row][indexes.owner]).trim() === String(ownerId).trim()) {
      return {
        elegible: indexes.eligible >= 0 ? normalizeYes_(values[row][indexes.eligible]) : 'SI',
        pipelineId: indexes.pipeline >= 0 ? String(values[row][indexes.pipeline]).trim() : '',
        pipelineStageId: String(values[row][indexes.stage]).trim()
      };
    }
  }
  return null;
}

function normalizeHeader_(value) {
  return String(value).trim().toLowerCase().replace(/\s+/g, '_');
}

function normalizeYes_(value) {
  return String(value).trim().toUpperCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
}

function first_() {
  for (let i = 0; i < arguments.length; i++) {
    if (arguments[i] !== undefined && arguments[i] !== null && arguments[i] !== '') return arguments[i];
  }
  return '';
}

function numberOrNull_(value) {
  if (value === '' || value === null || value === undefined) return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function jsonResponse_(body) {
  return ContentService
    .createTextOutput(JSON.stringify(body))
    .setMimeType(ContentService.MimeType.JSON);
}

