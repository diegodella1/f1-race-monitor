# F1 Pit · Diego / DualSense

Servicio independiente para Raspberry Pi OS con systemd y Python 3.10 o superior. La PS5 envía UDP por LAN. La Raspberry guarda tandas en SQLite y sirve el tablero en 127.0.0.1:3470. El navegador consulta cada cuatro segundos. El vínculo “Reglajes base” abre el cuaderno con 432 combinaciones estimadas. El historial solo muestra datos capturados.

## Instalación en la Raspberry

Reservá IP locales para la Play y la Raspberry. Desde una carpeta nueva, con acceso al repo, ejecutá lo siguiente. Reemplazá la IP de ejemplo por la de la **Play**. No ejecutes el instalador desde un checkout de producción del monitor.

```bash
git clone --single-branch --branch feature/f1pit https://github.com/diegodella1/f1-race-monitor.git f1pit-src
cd f1pit-src/f1pit
python3 -m unittest -v
python3 smoke.py
sudo bash install.sh 192.168.1.50
sudo grep '^PIT_PASSWORD=' /etc/f1pit.env
```

La prueba smoke requiere 20778 UDP y 3470 TCP libres. Genera datos ficticios en una base temporal. Corré esa prueba antes de instalar. El instalador genera la contraseña al instalar por primera vez. Usuario **pit**. Guardala en tu gestor y no la compartas. Para cambiar IP o contraseña editá /etc/f1pit.env y reiniciá con sudo systemctl restart f1pit. La contraseña debe tener al menos 20 caracteres ASCII aleatorios.

## Acceso privado

En Cloudflare Zero Trust protegé f1pit.diegodella.ar con Access, aplicación self-hosted limitada a tu correo, sin bypass. En el túnel que corre en esa misma Raspberry agregá un hostname publicado **f1pit.diegodella.ar** con servicio **http://127.0.0.1:3470**. Si el túnel se administra por archivo, agregá ese hostname y service antes del fallback y asociá el DNS al túnel. Conservá las demás rutas. Evitá caché. Usá HTTPS y comprobá desde una ventana privada que primero aparece Access y después el usuario pit. No abras el puerto UDP a Internet. Permití UDP 20778 solo desde la consola en el firewall local.

Sin túnel podés probar por SSH desde la notebook con `ssh -L 3470:127.0.0.1:3470 usuario@IP_RASPBERRY` y abrir http://127.0.0.1:3470 en la notebook.

## PS5 → F1 25 → Telemetría

- Telemetría UDP activada. Difusión desactivada.
- Destino IP local de la **Raspberry**. Puerto **20778**. Frecuencia **20 Hz**.
- Autos 2025. Formato UDP 2025 o 2026. Para conservar el monitor anterior, elegí formato **2026** y activá PIT_RELAY=1 en /etc/f1pit.env si el monitor escucha en 127.0.0.1 o todas las interfaces, puerto 20777 en esa misma Raspberry. Reiniciá F1 Pit y verificá ambos tableros. El reenvío es opcional, solo para paquetes 2026. Si el monitor filtra por IP de origen, va a ver loopback. La consola envía a un único destino.
- Probá Austria en seco. Verificá el indicador UDP, completá una vuelta, compará alas, presiones, tiempos y ayudas contra el juego. Hacé al menos tres vueltas limpias. Volvé a boxes y modificá un solo valor si el evento lo permite. Repetí con goma, clima y combustible similares. Con parque cerrado guardá el cambio para otra sesión.

## Qué mide

Cada cruce de meta detectado por incremento de vuelta registra el último tiempo. Separa bloques por paso por boxes, cambio de sesión, reinicio, pausa de señal de más de 90 segundos o diferencias de reglaje, compuesto, clima o ayudas al inicio de vuelta. Una vuelta marcada inválida, de entrada o salida, iniciada a medias o con reglaje modificado en marcha queda fuera de la mediana cuando se detecta. Puede faltar la última vuelta si el juego termina sin emitir el siguiente número de vuelta. Los flashbacks cortan el bloque, sin borrar vueltas ya guardadas. No reconstruye historial perdido, tráfico ni safety car. Duración, carga, desgaste y equipo no se igualan automáticamente.

La vista muestra los últimos 40 bloques por pista. La base conserva los anteriores. La comparación toma la tanda previa con vuelta válida y reglaje disponible para la misma pista, clima, compuesto, sesión, fórmula y ayudas. El juego puede omitir algunos campos. Freno motor es un campo del protocolo y puede no estar disponible en el menú. Los ajustes manuales de la guía base quedan en el navegador, separados del historial.

Las recomendaciones son hipótesis deterministas. Exigen tres vueltas válidas, 60 muestras relevantes, al menos 12 % por encima del umbral y repetición en dos vueltas. Se usa la magnitud del slip ratio trasero superior a 0,18 al acelerar o delantero superior a 0,20 al frenar. Primero se considera frenada. No se infiere una causa única. Se recomienda cambiar un parámetro a mano y comparar. No hay escritura en PS5 ni envío de telemetría a una API de IA.

## Operación

- Estado y errores con `sudo systemctl status f1pit` y `sudo journalctl -u f1pit -n 50`.
- Datos en /var/lib/f1pit/pit.sqlite. Para copiar la base con el servicio activo usá la API backup de SQLite. No publiques la base ni el archivo de entorno.
- Para volver atrás cambiá el destino de la consola al original, deshabilitá la ruta específica del túnel y ejecutá `sudo systemctl disable --now f1pit`. La base se conserva.
- Fuentes del protocolo [EA Sports F1 25 y Season Pack](https://forums.ea.com/blog/f1-games-game-info-hub-en/ea-sports%E2%84%A2-f1%C2%AE25-2026-season-pack-udp-specification/12187347). Los tests utilizan paquetes sintéticos. Pendiente validar en hardware real.
