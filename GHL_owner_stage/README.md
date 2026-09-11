# Flujo GHL: OWNER asignado -> etapa correspondiente

Este flujo usa la pestaña `Registros` de Google Sheets como tabla de asignación:

- `ghl_user_id`: ID del owner en GHL.
- `elegible`: debe ser `SI` (también acepta `Sí`).
- `pipeline_id`: pipeline permitido para esa fila.
- `pipeline_stage_id`: etapa que se aplicará a la oportunidad.

## 1. Crear el Web App en Google Sheets

1. Abre la hoja y entra a **Extensiones > Apps Script**.
2. Copia el contenido de `Code.gs` al editor.
3. En **Configuración del proyecto > Propiedades del script**, agrega:
   - `SPREADSHEET_ID`: texto entre `/d/` y `/edit` en la URL de la hoja.
   - `SHEET_NAME`: `Registros`.
   - `GHL_TOKEN`: Private Integration Token de la subcuenta GHL.
   - `WEBHOOK_SECRET`: una cadena aleatoria larga, distinta del token.
4. En GHL, el token necesita los scopes `opportunities.readonly` y
   `opportunities.write` (el script actualmente usa la escritura; readonly queda
   recomendado para diagnóstico y ampliaciones).
5. Pulsa **Implementar > Nueva implementación > Aplicación web**.
6. Ejecutar como: **Yo**. Acceso: **Cualquier usuario**.
7. Autoriza y copia la URL terminada en `/exec`.

URL final del webhook:

```text
https://script.google.com/macros/s/IMPLEMENTACION/exec?key=TU_WEBHOOK_SECRET
```

No pongas `GHL_TOKEN` en la URL ni en la hoja.

## 2. Crear el workflow en GHL

1. Crea un workflow basado en oportunidades.
2. Trigger: cambio de asignación/owner de la oportunidad. Si tu cuenta no muestra
   ese trigger, usa **Opportunity Changed** con filtro **Assigned User has changed**.
3. Agrega un filtro para ejecutar solo en el pipeline deseado.
4. Acción: **Webhook** o **Custom Webhook**, método `POST`, URL del paso anterior.
5. Encabezado: `Content-Type: application/json`.
6. Envía este JSON, insertando los valores dinámicos equivalentes de tu editor:

```json
{
  "opportunityId": "{{opportunity.id}}",
  "assignedTo": "{{opportunity.assigned_to}}",
  "pipelineId": "{{opportunity.pipeline_id}}",
  "pipelineStageId": "{{opportunity.pipeline_stage_id}}",
  "opportunityName": "{{opportunity.name}}",
  "status": "{{opportunity.status}}",
  "monetaryValue": "{{opportunity.monetary_value}}"
}
```

Los nombres exactos de los *custom values* pueden variar en el editor de GHL;
selecciónalos desde el selector, no los escribas manualmente. El script también
acepta el formato nativo del evento API (`id`, `assignedTo`, `pipelineId`, etc.).

## 3. Evitar ciclos y probar

Cambiar la etapa puede volver a disparar un workflow configurado de forma muy
amplia. Por eso el trigger debe ser específicamente **cambio de owner**, no cambio
general de oportunidad. Además, el script no escribe si la etapa ya es la correcta.

Prueba primero con una oportunidad controlada:

1. Asigna a Felipe: debe tomar el stage de su fila.
2. Revisa **Apps Script > Ejecuciones**.
3. Confirma la etapa en GHL.
4. Prueba un owner no listado: responde `OWNER_NO_CONFIGURADO` y no cambia nada.
5. Prueba un pipeline distinto: responde `PIPELINE_NO_COINCIDE`.

Cada cambio de código requiere crear una **nueva versión** de la implementación
para que el Web App publicado use la actualización.
