-- Versión anonimizada para el anexo de la tesis (O09). Se reemplazaron esquemas personales, enlaces de base de datos,
-- códigos y nombres de supervisores y jefes regionales por marcadores <...>. La lógica de cálculo no se modificó.
--validar para cierre de mes
--select distinct fecha from ESQ_BI.REP_CARTERA_COB_3_HIST order by 1;
--select distinct fecha from ESQ_BI_HIST.REP_CARTERA_COB_3_HIST@<DBLINK_BI> order by 1;

--cambiar ESQ_BI.Rep_Cob_Reemplazos por ESQ_USUARIO_1.CIA_RECU_REEMPLAZOS
BEGIN EXECUTE IMMEDIATE 'DROP TABLE creditos_asig PURGE'; EXCEPTION WHEN OTHERS THEN NULL; END;
/
CREATE TABLE creditos_asig AS
SELECT DISTINCT h.fecha, h.codusuario, h.cuentaoperacion, TRIM(SUBSTR(h.cuentaoperacion,1,INSTR(h.cuentaoperacion,'-')-1))*1 cuenta,
TRIM(SUBSTR(h.cuentaoperacion,INSTR(h.cuentaoperacion,'-')+1, LENGTH(h.cuentaoperacion)))*1 operacion, r.pepais, r.petdoc, r.pendoc, 
(SELECT u.funcion FROM ESQ_USUARIO_1.usuario u WHERE TRIM(u.nombre) = TRIM(h.codusuario) AND u.fecha = to_date('01.01.2026','dd.mm.rrrr')) funcion,--*    
(SELECT u.cargo   FROM ESQ_USUARIO_1.usuario u WHERE TRIM(u.nombre) = TRIM(h.codusuario) AND u.fecha = to_date('01.01.2026','dd.mm.rrrr')) cargo,--*   
(SELECT u.super   FROM ESQ_USUARIO_1.usuario u WHERE TRIM(u.nombre) = TRIM(h.codusuario) AND u.fecha = to_date('01.01.2026','dd.mm.rrrr')) super,--*
NVL(h.dias_atraso,x.dias_atraso) dias_atraso,
(CASE WHEN NVL(NVL(h.dias_atraso,x.dias_atraso),0) <= 0 THEN '0. Al dia'  
      WHEN NVL(h.dias_atraso,x.dias_atraso) >    0 AND NVL(h.dias_atraso,x.dias_atraso) <  30 THEN '1. De 1 a 30'  
      WHEN NVL(h.dias_atraso,x.dias_atraso) >=  30 AND NVL(h.dias_atraso,x.dias_atraso) <  60 THEN '2. De 31 a 60' 
      WHEN NVL(h.dias_atraso,x.dias_atraso) >=  60 AND NVL(h.dias_atraso,x.dias_atraso) <  90 THEN '3. De 61 a 90'  
      WHEN NVL(h.dias_atraso,x.dias_atraso) >=  90 AND NVL(h.dias_atraso,x.dias_atraso) < 120 THEN '4. De 91 a 120' 
      WHEN NVL(h.dias_atraso,x.dias_atraso) >= 120 AND NVL(h.dias_atraso,x.dias_atraso) < 180 THEN '5. De 121 a 180'  
      WHEN NVL(h.dias_atraso,x.dias_atraso) >= 180 THEN '6. Mas de 180' ELSE 'otro' END) tramo_asignado_contable, 
NVL(h.saldo_capital,x.saldo_capital) saldo_capital, NVL(h.moneda,x.moneda) moneda, h.numero_cuotas_vencidas, h.monto_cuota_vencida
FROM ESQ_BI.REP_CARTERA_COB_3_HIST h,--ESQ_BI_HIST.REP_CARTERA_COB_3_HIST@<DBLINK_BI> h
fsr008 r, fsd001 a, asig_aux x
WHERE h.canal = 'GESTOR' AND h.estado_bantotal not in ('ENVIADO A RL','C. JUDICIAL') AND h.fecha between to_date('&fecha_ini','dd.mm.rrrr') AND 
to_date('&fecha_fin','dd.mm.rrrr') AND h.fecha not in (--* dias no laborables
     to_date('01.01.2026','dd.mm.rrrr'),to_date('04.01.2026','dd.mm.rrrr'),to_date('11.01.2026','dd.mm.rrrr'),to_date('18.01.2026','dd.mm.rrrr'),
     to_date('25.01.2026','dd.mm.rrrr')
) AND r.pgcod = 1 AND r.cttfir = 'T' AND r.ttcod = 1 AND r.ctnro = SUBSTR(h.cuentaoperacion,1,INSTR(h.cuentaoperacion,'-')-1) AND r.pepais = a.pepais AND
r.petdoc = a.petdoc AND r.pendoc = a.pendoc AND h.canal = x.canal(+) AND h.cuentaoperacion = x.cuentaoperacion(+) AND h.fecha = x.fecha(+);
/
CREATE INDEX creditos_asig_inx_0 ON creditos_asig (fecha, cuentaoperacion);
ANALYZE TABLE creditos_asig ESTIMATE STATISTICS;
/
BEGIN EXECUTE IMMEDIATE 'DROP TABLE creditos_asig_final PURGE'; EXCEPTION WHEN OTHERS THEN NULL; END;
/
CREATE TABLE creditos_asig_final AS
SELECT d.*,
(SELECT a.codusuario              FROM creditos_asig a WHERE a.fecha = d.fecha_ini AND a.cuentaoperacion = d.cuentaoperacion) usuario_ini,
(SELECT a.saldo_capital           FROM creditos_asig a WHERE a.fecha = d.fecha_ini AND a.cuentaoperacion = d.cuentaoperacion) capital_ini,
(SELECT a.dias_atraso             FROM creditos_asig a WHERE a.fecha = d.fecha_ini AND a.cuentaoperacion = d.cuentaoperacion) dias_ini,
(SELECT a.tramo_asignado_contable FROM creditos_asig a WHERE a.fecha = d.fecha_ini AND a.cuentaoperacion = d.cuentaoperacion) tramo_ini,
(SELECT a.codusuario              FROM creditos_asig a WHERE a.fecha = d.fecha_fin AND a.cuentaoperacion = d.cuentaoperacion) usuario_fin, 
(SELECT a.saldo_capital           FROM creditos_asig a WHERE a.fecha = d.fecha_fin AND a.cuentaoperacion = d.cuentaoperacion) capital_fin,
(SELECT a.dias_atraso             FROM creditos_asig a WHERE a.fecha = d.fecha_fin AND a.cuentaoperacion = d.cuentaoperacion) dias_fin,
(SELECT a.tramo_asignado_contable FROM creditos_asig a WHERE a.fecha = d.fecha_fin AND a.cuentaoperacion = d.cuentaoperacion) tramo_fin,
(SELECT a.funcion                 FROM creditos_asig a WHERE a.fecha = d.fecha_fin AND a.cuentaoperacion = d.cuentaoperacion) funcion,
(SELECT a.cargo                   FROM creditos_asig a WHERE a.fecha = d.fecha_fin AND a.cuentaoperacion = d.cuentaoperacion) cargo,
(SELECT a.super                   FROM creditos_asig a WHERE a.fecha = d.fecha_fin AND a.cuentaoperacion = d.cuentaoperacion) super,
(SELECT a.numero_cuotas_vencidas  FROM creditos_asig a WHERE a.fecha = d.fecha_ini AND a.cuentaoperacion = d.cuentaoperacion) cuotas_ini,
(SELECT a.numero_cuotas_vencidas  FROM creditos_asig a WHERE a.fecha = d.fecha_fin AND a.cuentaoperacion = d.cuentaoperacion) cuotas_fin,
(SELECT a.monto_cuota_vencida     FROM creditos_asig a WHERE a.fecha = d.fecha_ini AND a.cuentaoperacion = d.cuentaoperacion) cuota_vencida_ini,
(SELECT a.monto_cuota_vencida     FROM creditos_asig a WHERE a.fecha = d.fecha_fin AND a.cuentaoperacion = d.cuentaoperacion) cuota_vencida_fin
FROM (
    SELECT DISTINCT t.cuentaoperacion, t.cuenta, t.operacion, MAX(DECODE(j.jaql114mda,0,'PEN','USD')) moneda, t.pepais, t.petdoc, t.pendoc, min(t.fecha) fecha_ini,
    MAX(t.fecha) fecha_fin FROM creditos_asig t, jaql114 j
    WHERE j.jaql114fech = to_date('31.12.2025','dd.mm.rrrr')--*
    AND j.jaql114emp = 1 AND j.jaql114cta = t.cuenta AND j.jaql114oper = t.operacion
    GROUP BY t.cuentaoperacion, t.cuenta, t.operacion, t.pepais, t.petdoc, t.pendoc 
) d;
/
ANALYZE TABLE creditos_asig_final ESTIMATE STATISTICS;     
CREATE INDEX creditos_asig_final_inx_0 ON creditos_asig_final(cuenta, operacion);
/
BEGIN EXECUTE IMMEDIATE 'DROP TABLE result_asig1 PURGE'; EXCEPTION WHEN OTHERS THEN NULL; END;
/
CREATE TABLE result_asig1 AS
SELECT e.*,
(SELECT COUNT(val) FROM indicador i WHERE SUBSTR(e.tramo_ini,1,1) = i.ini AND SUBSTR(e.tramo_asignado_contable_cierre,1,1) = i.fin AND i.des = 'liberacion') lib,
(SELECT COUNT(val) FROM indicador i WHERE SUBSTR(e.tramo_ini,1,1) = i.ini AND SUBSTR(e.tramo_asignado_contable_cierre,1,1) = i.fin AND i.des = 'contencion') con,
(SELECT COUNT(val) FROM indicador i WHERE SUBSTR(e.tramo_ini,1,1) = i.ini AND SUBSTR(e.tramo_proyectado_contable,1,1)      = i.fin AND i.des = 'liberacion') lib_proy,
(SELECT COUNT(val) FROM indicador i WHERE SUBSTR(e.tramo_ini,1,1) = i.ini AND SUBSTR(e.tramo_proyectado_contable,1,1)      = i.fin AND i.des = 'contencion') con_proy
FROM (
    SELECT f.*,
    (CASE WHEN NVL(f.dias_proyectados,0) <= 0 THEN '0. Al dia'                             
          WHEN f.dias_proyectados >    0 AND f.dias_proyectados <  30 THEN '1. De 1 a 30'  
          WHEN f.dias_proyectados >=  30 AND f.dias_proyectados <  60 THEN '2. De 31 a 60'   
          WHEN f.dias_proyectados >=  60 AND f.dias_proyectados <  90 THEN '3. De 61 a 90'  
          WHEN f.dias_proyectados >=  90 AND f.dias_proyectados < 120 THEN '4. De 91 a 120' 
          WHEN f.dias_proyectados >= 120 AND f.dias_proyectados < 180 THEN '5. De 121 a 180'  
          WHEN f.dias_proyectados >= 180 THEN '6. Mas de 180' ELSE 'otro' END) tramo_proyectado_contable FROM (
        SELECT d.*,
        (CASE WHEN NVL(d.dia_contable_cierre,0) <= 0 THEN '0. Al dia'                                
              WHEN d.dia_contable_cierre >    0 AND d.dia_contable_cierre < 30 THEN '1. De 1 a 30'  
              WHEN d.dia_contable_cierre >=  30 AND d.dia_contable_cierre < 60 THEN '2. De 31 a 60'   
              WHEN d.dia_contable_cierre >=  60 AND d.dia_contable_cierre < 90 THEN '3. De 61 a 90'  
              WHEN d.dia_contable_cierre >=  90 AND d.dia_contable_cierre < 120 THEN '4. De 91 a 120' 
              WHEN d.dia_contable_cierre >= 120 AND d.dia_contable_cierre < 180 THEN '5. De 121 a 180'  
              WHEN d.dia_contable_cierre >= 180 THEN '6. Mas de 180' ELSE 'otro' END) tramo_asignado_contable_cierre,     
        d.dia_contable_cierre +( last_day(to_date('&fecha_fin','dd.mm.rrrr')) - to_date('&fecha_fin','dd.mm.rrrr')) dias_proyectados FROM (
            SELECT t.cuentaoperacion, t.cuenta, t.operacion, t.moneda, t.pepais, t.petdoc, t.pendoc, t.funcion, t.cargo, t.super, t.fecha_ini, t.fecha_fin,
            t.usuario_ini, t.capital_ini, 
	    (DECODE(t.moneda, 'PEN', t.capital_ini, 
                        t.capital_ini*ESQ_USUARIO_1.FN_TIPO_CAMBIO_FIJO(to_date('31.12.2025','dd.mm.rrrr')))) capital_ini_mn,--* setear el tipo de cambio del mes anterior  contable
            t.dias_ini, t.tramo_ini,
            TRIM(NVL((SELECT r.codigo_reemplazo FROM ESQ_BI.Rep_Cob_Reemplazos r---ESQ_USUARIO_1.CIA_RECU_REEMPLAZOS r
                      WHERE TRIM(r.codigo) = TRIM(t.usuario_fin) AND t.fecha_fin BETWEEN r.fecha_ini AND r.fecha_fin AND 
                      r.estado IN ('V','C','D')),t.usuario_fin)) usuario_fin, t.capital_fin, t.dias_fin, t.tramo_fin,
            NVL(q.bcprod,99) cod_estado, (SELECT e.cenom FROM fst026 e WHERE e.cecod = NVL(q.bcprod,99)) estado, -1*SUM(q.bcsdmo) saldo_capital_cierre,
            ESQ_BI.REP_FN_DIAATR_NO_CERO_CVD19(P_FECPRO => to_date('&fecha_fin','dd.mm.rrrr'), P_PGCOD  => q.bcemp,  P_SCMOD  => q.bcmod,  
                                                 P_SCSUC  => q.bcsuc,                            P_SCMDA  => q.bcmda,  P_SCPAP  => q.bcpap,
                                                 P_SCCTA  => q.bccta,                            P_SCOPER => q.bcoper, P_SCSBOP => q.bcsbop, 
                                                 P_SCTOPE => q.bctop, P_FECVEN => q.bcfvto) dia_contable_cierre, t.cuotas_ini, t.cuotas_fin, t.cuota_vencida_ini, 
            t.cuota_vencida_fin FROM fsh012 q, creditos_asig_final t
            WHERE q.bcemp(+) =1 AND q.bccta(+) = t.cuenta AND q.bcoper(+) = t.operacion AND q.bcfech(+) =  to_date('&fecha_fin','dd.mm.rrrr') AND 
            SUBSTR(q.bcrubr(+),1,4) in (1411,1414,1415,1416,1421,1424,1425,1426,8113,8123,8119,8129) AND q.bccta(+) <> 999999999 AND q.bcprod(+) <> 99 AND 
            q.bcmod(+) NOT IN (141, 117,180) AND ((q.bcmod(+) BETWEEN 101 AND 200) OR (q.bcmod(+) = 33))          
            GROUP BY t.cuentaoperacion, t.cuenta, t.operacion, t.moneda, t.pepais, t.petdoc, t.pendoc, t.funcion, t.cargo, t.super, t.fecha_ini, t.fecha_fin, 
            t.usuario_ini, t.capital_ini, t.dias_ini, t.tramo_ini, t.usuario_fin, t.capital_fin, t.dias_fin, t.tramo_fin, t.cuotas_ini, t.cuotas_fin, 
            t.cuota_vencida_ini, t.cuota_vencida_fin, q.bcemp, q.bcmod, q.bcsuc, q.bcmda, q.bcpap, q.bccta, q.bcoper, q.bcsbop, q.bctop, q.bcfvto, q.bcprod    
        ) d        
    )f
) e;
/
BEGIN EXECUTE IMMEDIATE 'DROP TABLE result_asig2 PURGE'; EXCEPTION WHEN OTHERS THEN NULL; END;
/
CREATE TABLE result_asig2 AS
SELECT a.*,met*a.capital_ini_mn meta_mn, 
CASE WHEN a.cod_estado=99 OR ((SUBSTR(a.tramo_ini,1,1)='0' AND a.DIA_CONTABLE_CIERRE=0) OR (a.DIA_CONTABLE_CIERRE<a.dias_ini AND lib+con>0)) THEN a.capital_ini_mn END saldo_lib_con_mn,
CASE WHEN a.dias_proyectados < a.dias_ini AND lib_proy + con_proy > 0 THEN a.capital_ini_mn END saldo_lib_con_mn_p, prioridad_call FROM result_asig1 a
LEFT JOIN meta b ON SUBSTR(a.tramo_ini,1,1) = b.seg
LEFT JOIN ESQ_BI.REP_CARTERA_COB_3_HIST c--ESQ_BI_HIST.REP_CARTERA_COB_3_HIST@<DBLINK_BI> c
          ON a.cuentaoperacion=c.cuentaoperacion AND a.fecha_fin=c.fecha AND c.canal='GESTOR' AND c.estado_bantotal NOT IN ('ENVIADO A RL','C. JUDICIAL');
/
BEGIN EXECUTE IMMEDIATE 'DROP TABLE asig_final_final PURGE'; EXCEPTION WHEN OTHERS THEN NULL; END;
/ 
CREATE TABLE asig_final_final AS
SELECT DISTINCT r.*, rs.regnom AS region, rs.scnom AS sucursal, rs.deszon AS zona, p.penom AS titular, CASE WHEN c.cta IS NOT NULL THEN 'convenio' END AS convenio, 
TO_DATE('&fecha_fin','dd.mm.rrrr') AS fecha_proceso FROM result_asig2 r
JOIN jaql114 j ON j.jaql114cta  = r.cuenta AND j.jaql114oper = r.operacion AND j.jaql114fech = to_date('31.12.2025','dd.mm.rrrr')--*
               AND SUBSTR(j.jaql114rubr,1,4) IN (1411,1414,1415,1416,1421,1424,1425,1426,8113,8123,8119,8129) AND j.jaql114cta <> 999999999 AND j.jaql114stat <> 99 
               AND j.jaql114mod NOT IN(141)
LEFT JOIN ESQ_CORE.regsuc rs ON rs.sucurs = j.jaql114suc
LEFT JOIN fsd001 p ON p.pepais = r.pepais AND p.petdoc = r.petdoc AND p.pendoc = r.pendoc
LEFT JOIN convenio c ON c.cta = r.cuenta  AND c.ope = r.operacion;
/
ANALYZE TABLE asig_final_final ESTIMATE STATISTICS;
CREATE INDEX asig_final_final_inx_0 ON asig_final_final(cuenta, operacion);     
/
BEGIN EXECUTE IMMEDIATE 'DROP TABLE asig_efec PURGE'; EXCEPTION WHEN OTHERS THEN NULL; END;
/
CREATE TABLE asig_efec AS
SELECT DISTINCT t.cuentaoperacion, t.cuenta, t.operacion, t.moneda, t.pepais, t.petdoc, t.pendoc, t.funcion, t.cargo, t.super, t.fecha_ini, t.fecha_fin, 
t.usuario_ini, t.capital_ini, t.capital_ini_mn, t.dias_ini, t.tramo_ini, t.usuario_fin, t.capital_fin, t.dias_fin, t.tramo_fin, t.cod_estado, t.estado, 
t.saldo_capital_cierre, t.dia_contable_cierre, t.cuotas_ini, t.cuotas_fin, t.cuota_vencida_ini, t.cuota_vencida_fin, t.tramo_asignado_contable_cierre, 
t.dias_proyectados, t.tramo_proyectado_contable, t.lib, t.con, t.lib_proy, t.con_proy, t.meta_mn, t.saldo_lib_con_mn, t.saldo_lib_con_mn_p, t.prioridad_call, 
t.region, t.sucursal, t.zona, t.titular, t.convenio, t.fecha_proceso, 
pq_act_montos_rec.fn_cant_cuo_pag_f(q.bcemp, q.bcmod, q.bcsuc, q.bcmda, q.bcpap, q.bccta, q.bcoper, q.bcsbop, q.bctop, TO_DATE('&fecha_fin','dd.mm.rrrr'), t.fecha_ini)cuotas_pagadas_f,
pq_act_montos_rec.fn_monto_cuo_pag(q.bcemp, q.bcmod, q.bcsuc, q.bcmda, q.bcpap, q.bccta, q.bcoper, q.bcsbop, q.bctop, TO_DATE('&fecha_fin','dd.mm.rrrr'), t.fecha_ini) monto_pagado
FROM asig_final_final t
LEFT JOIN fsh012 q ON q.bccta = t.cuenta AND q.bcoper = t.operacion AND q.bcemp = 1 AND q.bcfech = to_date('31.12.2025','dd.mm.rrrr')--*
WHERE (q.bcrubr IS NULL OR SUBSTR(q.bcrubr, 1, 4) IN (1411,1414,1415,1416,1421,1424,1425,1426,8113,8123,8119,8129)) AND (q.bccta IS NULL OR q.bccta <> 999999999) AND 
(q.bcprod IS NULL OR q.bcprod <> 99) AND (q.bcmod IS NULL OR q.bcmod NOT IN (141,117,180)) AND ((q.bcmod BETWEEN 101 AND 200) OR (q.bcmod = 33) OR q.bcmod IS NULL);
/
BEGIN EXECUTE IMMEDIATE 'DROP TABLE tabla_temp_LP PURGE'; EXCEPTION WHEN OTHERS THEN NULL; END;
/
CREATE TABLE tabla_temp_LP AS
SELECT p.cuentaoperacion, p.cuenta, p.operacion, p.moneda, p.pepais, p.petdoc, p.pendoc, p.funcion, p.cargo, p.super, p.fecha_ini, p.fecha_fin, p.usuario_ini, 
p.capital_ini, p.capital_ini_mn, p.dias_ini, p.tramo_ini, p.usuario_fin, p.capital_fin, p.dias_fin, p.tramo_fin, p.cod_estado, p.estado, p.saldo_capital_cierre, 
p.dia_contable_cierre, p.cuotas_ini, p.cuotas_fin, p.cuota_vencida_ini, 
(CASE WHEN p.cuota_vencida_ini > 0 THEN p.cuota_vencida_ini ELSE 0 end) * 
    DECODE(p.moneda, 'PEN', 1, ESQ_USUARIO_1.FN_TIPO_CAMBIO_FIJO(to_date('31.12.2025','dd.mm.rrrr'))) cuota_vencida_ini_mn,--*
p.cuota_vencida_fin, p.tramo_asignado_contable_cierre, p.dias_proyectados, p.tramo_proyectado_contable, p.lib, p.con,p.lib_proy, p.con_proy, p.meta_mn, 
p.saldo_lib_con_mn, p.saldo_lib_con_mn_p, p.prioridad_call, p.region, p.sucursal, p.zona, p.titular, p.convenio, p.fecha_proceso, p.cuotas_pagadas_f, p.monto_pagado, 
(CASE WHEN p.monto_pagado >= 0 AND p.monto_pagado >= p.cuota_vencida_ini THEN p.cuota_vencida_ini ELSE 0 END) capital_pagado,
(CASE WHEN p.monto_pagado >= 0 AND p.monto_pagado >= p.cuota_vencida_ini THEN p.cuota_vencida_ini ELSE 0 END) *
   DECODE(p.moneda, 'PEN', 1, ESQ_USUARIO_1.FN_TIPO_CAMBIO_FIJO(to_date('31.12.2025','dd.mm.rrrr'))) capital_pagado_mn,--*
 CASE WHEN p.monto_pagado >= 0 AND (p.monto_pagado<p.cuota_vencida_ini)  THEN p.monto_pagado WHEN p.monto_pagado >= 0 AND (p.monto_pagado>p.cuota_vencida_ini)
     THEN (p.monto_pagado-p.cuota_vencida_ini) ELSE 0 END amortizacion,
(CASE WHEN p.monto_pagado >= 0 AND ( p.monto_pagado < p.cuota_vencida_ini)  THEN p.monto_pagado WHEN p.monto_pagado >= 0 AND (p.monto_pagado > p.cuota_vencida_ini)
      THEN (p.monto_pagado -  p.cuota_vencida_ini) ELSE 0 end) * DECODE(p.moneda, 'PEN', 1, ESQ_USUARIO_1.FN_TIPO_CAMBIO_FIJO(to_date('31.12.2025','dd.mm.rrrr'))) amortizacion_mn,--*
CASE WHEN p.cuota_vencida_ini <= p.monto_pagado THEN p.cuotas_ini WHEN p.cod_estado='99' THEN p.cuotas_ini ELSE p.cuotas_pagadas_f END cuotas_pag_fin,
l.JAQL964DPTO DEPARTAMENTO, l.JAQL964PROVI PROVINCIA,l.JAQL964DIS DISTRITO FROM asig_efec p
LEFT JOIN JAQL964 l ON p.operacion = l.jaql964ope;
/
BEGIN EXECUTE IMMEDIATE 'DROP TABLE efectividad PURGE'; EXCEPTION WHEN OTHERS THEN NULL; END;
/
CREATE TABLE efectividad AS
SELECT CUENTAOPERACION, CUENTA, OPERACION, U.MONEDA, PEPAIS, PETDOC, PENDOC, FUNCION, CARGO, SUPER, FECHA_INI, FECHA_FIN, USUARIO_INI, CAPITAL_INI, CAPITAL_INI_MN, 
DIAS_INI, TRAMO_INI, USUARIO_FIN, CAPITAL_FIN, DIAS_FIN, TRAMO_FIN, COD_ESTADO, U.ESTADO, SALDO_CAPITAL_CIERRE, DIA_CONTABLE_CIERRE, CUOTAS_INI, CUOTAS_FIN,
CUOTA_VENCIDA_INI, CUOTA_VENCIDA_INI_MN AS CUOTAVENCIDA_INI_MN, CUOTA_VENCIDA_FIN, TRAMO_ASIGNADO_CONTABLE_CIERRE, DIAS_PROYECTADOS, TRAMO_PROYECTADO_CONTABLE, LIB, CON, LIB_PROY, CON_PROY, 
META_MN, SALDO_LIB_CON_MN, SALDO_LIB_CON_MN_P, PRIORIDAD_CALL, U.REGION, SUCURSAL, U.ZONA, TITULAR, CAST(NULL AS DATE) FECHA_REG, CAST(NULL AS VARCHAR2(10)) TIPO_REG, 
CONVENIO, FECHA_PROCESO, CUOTAS_PAGADAS_F, MONTO_PAGADO, CAPITAL_PAGADO, CAPITAL_PAGADO_MN AS CAPITALPAGADO_MN, AMORTIZACION, AMORTIZACION_MN AS AMORTIZACION_MN, CUOTAS_PAG_FIN,
CAST(NULL AS VARCHAR2(10)) AS "Reprogramados", CAST(NULL AS VARCHAR2(10)) AS "Refinanciada", CASE WHEN C."CTA & OPERACIÓN" IS NULL THEN '-' ELSE C.CARTERA END "Tipo Créd Inicial",
CASE WHEN CUOTA_VENCIDA_INI < 0 AND CAPITAL_PAGADO_MN = 0 THEN 'CUOTA VENCIDA NEGATIVA SIN PAGO'
     WHEN CUOTA_VENCIDA_INI < 0 AND CAPITAL_PAGADO_MN <> 0 THEN 'CUOTA VENCIDA NEGATIVA CON PAGO' ELSE 'CUOTA VENCIDA POSITIVA' END AS "TIPO CUOTA VENCIDA",
CASE WHEN CUOTA_VENCIDA_INI < 0 AND U.MONEDA = 'PEN' THEN (CUOTA_VENCIDA_INI * -1) 
     WHEN CUOTA_VENCIDA_INI < 0 AND U.MONEDA = 'USD' THEN (CUOTA_VENCIDA_INI * -1 * DECODE(p.moneda, 'PEN', 1, ESQ_USUARIO_1.FN_TIPO_CAMBIO_FIJO(to_date('31.12.2025','dd.mm.rrrr'))))
ELSE CUOTA_VENCIDA_INI_MN END AS CUOTA_VENCIDA_INI_MN,
CASE WHEN CAPITAL_PAGADO_MN < 0 THEN (CAPITAL_PAGADO_MN * -1) ELSE CAPITAL_PAGADO_MN END AS CAPITAL_PAGADO_MN, CAST(NULL AS NUMBER) AS AMORTIZACION__MN,
CAST(NULL AS NUMBER) AS "Cuotas Vencidas Recuperadas", CAST(NULL AS NUMBER) AS "Pagos anticipados", CAST(NULL AS NUMBER) AS "Pagos Parciales", CAST(NULL AS NUMBER(18,4)) AS META, 
CAPITAL_INI_MN AS "Capital Cartera Asignada", CAST(NULL AS NUMBER) AS "Meta S/.", CAST(NULL AS VARCHAR2(2)) AS "ASIGNA SI - NO", CAST(NULL AS VARCHAR2(30)) AS "ZONA DE GESTIÓN", 
CAST(NULL AS NUMBER) "N° ZONA", CAST(NULL AS VARCHAR2(50)) SUPERVISOR, CAST(NULL AS VARCHAR2(50)) RESPONSABLE, CAST(NULL AS VARCHAR2(3)) AS CARGO2, 
CASE WHEN TRAMO_INI = '2. De 31 a 60' OR TRAMO_INI = '3. De 61 a 90' THEN '3. De 31 a 90' ELSE TRAMO_INI END AS "SEGMENTO OK.", CAST(NULL AS VARCHAR2(2)) AS "FINAL OK.", 
CAST('-' AS VARCHAR2(1)) AS "BASE EXTERNA", DEPARTAMENTO, PROVINCIA, DISTRITO, CAST(NULL AS VARCHAR2(2)) AS "ASIGNA SI - NO LP", CAST(NULL AS VARCHAR2(30)) AS REGIONAL,
CAST('-' AS VARCHAR2(40)) AS RETIRO, CAST(NULL AS VARCHAR2(1)) AS TIENE_GESTION_CRM, CAST(NULL AS VARCHAR2(2)) AS OBSERVACION FROM tabla_temp_LP U
LEFT JOIN CIERRE_CARTERA C ON U.CUENTA || U.OPERACION = C."CTA & OPERACIÓN" AND C.MODULO = 108;
/
UPDATE EFECTIVIDAD
SET AMORTIZACION__MN = 
CASE WHEN (CASE WHEN CUOTA_VENCIDA_INI < 0 AND CAPITALPAGADO_MN <> 0 
                THEN MONTO_PAGADO - CASE WHEN CAPITALPAGADO_MN < 0 THEN (CAPITALPAGADO_MN * -1) ELSE CAPITALPAGADO_MN END 
           ELSE AMORTIZACION_MN END) < 0 THEN 0
ELSE (CASE WHEN CUOTA_VENCIDA_INI < 0 AND CAPITALPAGADO_MN <> 0 
           THEN MONTO_PAGADO - CASE WHEN CAPITALPAGADO_MN < 0 THEN (CAPITALPAGADO_MN * -1) ELSE CAPITALPAGADO_MN END 
      ELSE AMORTIZACION_MN END) 
END;
/
UPDATE EFECTIVIDAD
SET "Cuotas Vencidas Recuperadas" = 
CASE WHEN CUOTA_VENCIDA_INI_MN = 0 THEN 0 
ELSE CASE WHEN (CASE WHEN CAPITAL_PAGADO_MN < 0 THEN 0 ELSE CAPITAL_PAGADO_MN END) = 0 
          THEN CASE WHEN CUOTAS_PAG_FIN > 0 THEN AMORTIZACION__MN ELSE 0 END
     ELSE (CASE WHEN CAPITAL_PAGADO_MN<0 THEN 0 ELSE CAPITAL_PAGADO_MN END) END
END;
/
UPDATE EFECTIVIDAD
SET "Pagos anticipados" = 
CASE WHEN TRIM(ESTADO) = 'CANCELADA' THEN 
     CASE WHEN CAPITAL_PAGADO_MN < 0 THEN 0 ELSE CAPITAL_PAGADO_MN END + 
     CASE WHEN  AMORTIZACION__MN < 0 THEN 0 ELSE  AMORTIZACION__MN END - "Cuotas Vencidas Recuperadas"
ELSE 0 END;
/
UPDATE EFECTIVIDAD
SET "Pagos Parciales" = 
CASE WHEN CAPITAL_PAGADO_MN < 0 THEN 0 ELSE CAPITAL_PAGADO_MN END + 
CASE WHEN  AMORTIZACION__MN < 0 THEN 0  ELSE AMORTIZACION__MN END - "Cuotas Vencidas Recuperadas" - "Pagos anticipados";
/
--actualizar tabla EFECTIVIDAD_PERSONAL al inicio de mes
--TRUNCATE TABLE EFECTIVIDAD_PERSONAL;
--SELECT * FROM EFECTIVIDAD_PERSONAL FOR UPDATE
MERGE INTO EFECTIVIDAD E
USING (
    SELECT T.ROWID AS rid, 
    CASE WHEN T.SUPER IS NULL OR TRIM(T.SUPER) = '' OR TRIM(T.SUPER) = '<SUP_09>' 
         THEN NVL(MAX(P1.NOMBRE_RESPONSABLE), '') ELSE NVL(MAX(P2.NOMBRE_SUPERVISOR), '') END AS nuevo_supervisor FROM EFECTIVIDAD T
    LEFT JOIN EFECTIVIDAD_PERSONAL P1 ON T.USUARIO_FIN = P1.RESPONSABLE
    LEFT JOIN EFECTIVIDAD_PERSONAL P2 ON TRIM(T.SUPER) = P2.SUPERVISOR
    GROUP BY T.ROWID, T.SUPER
) X ON (E.ROWID = X.rid) WHEN MATCHED THEN UPDATE SET E.SUPERVISOR = X.nuevo_supervisor;
/
UPDATE EFECTIVIDAD E
SET META = 
CASE WHEN RESPONSABLE = 'PILOTO_CAMPAÑA' 
     THEN NVL(CASE WHEN TRAMO_INI IN ('0. Al dia','1. De 1 a 30') THEN 0.00 WHEN TRAMO_INI IN ('2. De 31 a 60'  ,'3. De 61 a 90') THEN 0.20
                   WHEN TRAMO_INI IN ('4. De 91 a 120')           THEN 0.02 WHEN TRAMO_INI IN ('5. De 121 a 180','6. Mas de 180') THEN 0.01 END, 0)
ELSE NVL(CASE WHEN TRAMO_INI IN ('0. Al dia','1. De 1 a 30') THEN 0.00 WHEN TRAMO_INI IN ('2. De 31 a 60'  ,'3. De 61 a 90') THEN 0.40
              WHEN TRAMO_INI IN ('4. De 91 a 120')           THEN 0.06 WHEN TRAMO_INI IN ('5. De 121 a 180','6. Mas de 180') THEN 0.04 END, 0) END;
/
UPDATE EFECTIVIDAD SET "Meta S/." = CUOTA_VENCIDA_INI_MN * META;
/
UPDATE EFECTIVIDAD
SET "ASIGNA SI - NO" = 
CASE WHEN "TIPO CUOTA VENCIDA" = 'CUOTA VENCIDA NEGATIVA SIN PAGO' THEN 'NO' 
     WHEN MONTO_PAGADO < 0 AND ("Cuotas Vencidas Recuperadas" + "Pagos anticipados" + "Pagos Parciales") = 0 THEN 'NO' 
     WHEN "Tipo Créd Inicial" = 'Prendar.' OR TRAMO_INI = '0. Al dia' OR TRAMO_INI = '1. De 1 a 30' THEN 'NO' ELSE 'SI' END;
/
MERGE INTO EFECTIVIDAD E
USING (
    SELECT T.ROWID AS rid, 
    CASE WHEN T.SUPER IS NULL OR TRIM(T.SUPER) = '' THEN NVL(MAX(P1.REGION), '') ELSE NVL(MAX(P2.REGION), '') END AS REGION 
    FROM EFECTIVIDAD T
    LEFT JOIN EFECTIVIDAD_PERSONAL P1 ON T.USUARIO_FIN = P1.RESPONSABLE
    LEFT JOIN EFECTIVIDAD_PERSONAL P2 ON TRIM(T.SUPER) = P2.SUPERVISOR
    GROUP BY T.ROWID, T.SUPER
) X ON (E.ROWID = X.rid) WHEN MATCHED THEN UPDATE SET E."ZONA DE GESTIÓN" = X.REGION;
/
MERGE INTO EFECTIVIDAD E
USING (
    SELECT T.ROWID AS rid, 
    CASE WHEN T.SUPER IS NULL OR TRIM(T.SUPER) = '' OR TRIM(T.SUPER) = '<SUP_09>' THEN NVL(MAX(P1.COD_REGION),'') 
    ELSE NVL(MAX(P2.COD_REGION),'') END AS COD_REGION FROM EFECTIVIDAD T
    LEFT JOIN EFECTIVIDAD_PERSONAL P1 ON T.USUARIO_FIN = P1.RESPONSABLE
    LEFT JOIN EFECTIVIDAD_PERSONAL P2 ON TRIM(T.SUPER) = P2.SUPERVISOR
    GROUP BY T.ROWID, T.SUPER
) X ON (E.ROWID = X.rid) WHEN MATCHED THEN UPDATE SET E."N° ZONA" = X.COD_REGION;
/
MERGE INTO EFECTIVIDAD E
USING (
    SELECT T.ROWID AS rid, NVL(P.NOMBRE_RESPONSABLE, '') AS NOMBRE_RESPONSABLE FROM EFECTIVIDAD T
    LEFT JOIN EFECTIVIDAD_PERSONAL P ON T.USUARIO_FIN = P.RESPONSABLE
) X ON (E.ROWID = X.rid) WHEN MATCHED THEN UPDATE SET E.RESPONSABLE = X.NOMBRE_RESPONSABLE;
/
MERGE INTO EFECTIVIDAD E
USING (
    SELECT T.ROWID AS rid, 
    NVL((SELECT P.CARGO FROM EFECTIVIDAD_PERSONAL P WHERE P.NOMBRE_RESPONSABLE = T.RESPONSABLE FETCH FIRST 1 ROWS ONLY), '') AS CARGO 
    FROM EFECTIVIDAD T
) X ON (E.ROWID = X.rid) WHEN MATCHED THEN UPDATE SET E.CARGO2 = X.CARGO;
/
UPDATE EFECTIVIDAD 
SET "FINAL OK." = 
CASE WHEN "ASIGNA SI - NO" = 'SI' AND 
    (CASE WHEN "ASIGNA SI - NO" = 'SI' AND FECHA_INI IN (LAST_DAY(FECHA_INI), LAST_DAY(FECHA_INI) - 1, LAST_DAY(FECHA_INI) - 2) AND 
               TRAMO_INI IN ('2. De 31 a 60','3. De 61 a 90') AND "Cuotas Vencidas Recuperadas"+"Pagos anticipados"+"Pagos Parciales"=0
          THEN 'NO' ELSE "ASIGNA SI - NO" END = 'NO' OR 
    CASE WHEN "ASIGNA SI - NO" = 'SI' AND FECHA_INI IN (LAST_DAY(FECHA_INI), LAST_DAY(FECHA_INI) - 1, LAST_DAY(FECHA_INI) - 2) AND 
              TRAMO_INI IN ('2. De 31 a 60','3. De 61 a 90') AND TRAMO_INI = '4. De 91 a 120' AND 
              "Cuotas Vencidas Recuperadas"+"Pagos anticipados"+"Pagos Parciales" = 0 THEN 'NO' ELSE "ASIGNA SI - NO" END = 'NO' OR 
    CASE WHEN ((FECHA_INI IN (LAST_DAY(FECHA_INI), LAST_DAY(FECHA_INI) - 1, LAST_DAY(FECHA_INI) - 2) AND 
              TRAMO_INI IN ('2. De 31 a 60', '3. De 61 a 90') AND "Cuotas Vencidas Recuperadas"+"Pagos anticipados"+"Pagos Parciales" = 0) 
              AND (TRAMO_INI = '5. De 121 a 180' AND "Cuotas Vencidas Recuperadas"+"Pagos anticipados"+"Pagos Parciales" = 0)) THEN 'NO' 
    ELSE "ASIGNA SI - NO" END = 'NO' OR 
    CASE WHEN FECHA_INI IN (LAST_DAY(FECHA_INI), LAST_DAY(FECHA_INI) - 1, LAST_DAY(FECHA_INI) - 2)  AND 
              "Cuotas Vencidas Recuperadas"+"Pagos anticipados"+"Pagos Parciales" = 0 THEN 'NO' ELSE "ASIGNA SI - NO" END = 'NO') 
THEN 'NO' ELSE "ASIGNA SI - NO" END;
/
--actualizar tabla EFECTIVIDAD_RETIRO al inicio de mes
--TRUNCATE TABLE EFECTIVIDAD_RETIRO;
--SELECT * FROM EFECTIVIDAD_RETIRO FOR UPDATE
MERGE INTO EFECTIVIDAD E 
USING EFECTIVIDAD_RETIRO R ON (E.CUENTAOPERACION = R.CUENTAOPERACION)
WHEN MATCHED THEN UPDATE SET E."BASE EXTERNA" = '1', E.RETIRO = 'ENVIADO A RL - POR HONRAMIENTO';
/
UPDATE EFECTIVIDAD 
SET "ASIGNA SI - NO LP" = 
CASE WHEN "Tipo Créd Inicial" = 'PJ Abo.' THEN 'NO' WHEN "BASE EXTERNA" = '1' AND "Cuotas Vencidas Recuperadas" = 0 THEN 'NO' 
ELSE "ASIGNA SI - NO" END;
/
UPDATE EFECTIVIDAD
SET REGIONAL = 
CASE WHEN TRIM(SUPER) IS NULL THEN NULL WHEN TRIM(SUPER) = '' THEN NULL 
     WHEN TRIM(SUPER) IN ('<SUP_01>','<SUP_02>','<SUP_03>','<SUP_04>','<SUP_05>','<SUP_06>','<SUP_07>','<SUP_08>') 
     THEN 'ZONA I - <JEFE_REGIONAL_A>' ELSE 'ZONA II - <JEFE_REGIONAL_B>' END;
/
UPDATE EFECTIVIDAD 
SET OBSERVACION = 
CASE WHEN "BASE EXTERNA" = '1' AND "Cuotas Vencidas Recuperadas" = 0 THEN 'NO' ELSE "ASIGNA SI - NO" END;
/
COMMIT;
/
SELECT * FROM EFECTIVIDAD
