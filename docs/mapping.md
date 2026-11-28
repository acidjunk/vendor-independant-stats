# Vendor fields to the vendor independent layer

What each mapper in `backend/wireless_stats/normalized/` does. Empty cell: the source does not deliver it. (I) = inferred, still to be checked on real data.

## AP side: `ApStatus`

| Normalized | Aruba new Central | Aruba classic | Mist `stats_ap` | uCentral state | NetExperience (I) |
|---|---|---|---|---|---|
| `site` (building key) | `siteName` | `site` | `site_id` to name via `/orgs/{id}/sites` | venue from owprov | `locationName` / `locationId` |
| `site_id` (key id, resolver tries it first) | `siteId` | | `site_id` | | `locationId` |
| `hostname` | `deviceName` | `name` | `name` | device description | `hostName` |
| `serial` | `serialNumber` | `serial` | `serial` | `serial` | `serialId` |
| `ap_mac` | `macAddress` | `macaddr` | `mac` | `serial` (is the base MAC) | `macAddress` |
| `up` (0/1) | `status` ONLINE / OFFLINE | `status` Up / Down | `status` connected / disconnected | owgw `connected` | `connected` |
| `clients` | `clientCount` | `client_count` | `num_clients` | count of `associations` | sum of `clients_*` |
| `uptime_s` | `uptimeInMillis` / 1000 | `uptime` (s, I) | `uptime` (s, I) | `unit.uptime` | `upTime` |
| `cpu_pct` | `cpuUtilization` (I) | `cpu_utilization` | `cpu_util` | `unit.cpu_load[0]` (I) | |
| `mem_free_bytes` | `memoryFree` (I) | `mem_free` | (`mem_total_kb` - `mem_used_kb`) x 1024 | `unit.memory.free` | `freeMemory` |

## AP side: `RadioStatus` (one per band)

| Normalized | Aruba new Central radio | Aruba classic radio | Mist `radio_stat.band_*` | uCentral `radios[]` | NetExperience (I) |
|---|---|---|---|---|---|
| `band` | `band` ("5 GHz") | `band` 0/1/2 (I) | key `band_24` / `band_5` / `band_6` | `band` ["5G"], else frequency | suffix `_2G` / `_5G` / `_6G` |
| `channel` | `channel` (string) | `channel` ("36E") | `channel` | `channel` | `channel_*` |
| `channel_width_mhz` | `bandwidth` ("80 MHz") | from channel suffix: + - 40, E 80, S 160 (I) | `bandwidth` | `channel_width` | |
| `tx_power_dbm` | `power` | `tx_power` | `power` | `tx_power` | |
| `noise_floor_dbm` | `noiseFloor` | | `noise_floor` | `survey[].noise` | `noiseFlr_*` |
| `util_pct` | `channelUtilization` | `utilization` | `util_all` | 100 x `survey.busy` / `survey.time` (I) | `channelUtil_*` |
| `util_tx_pct` | `txUtilization` | | `util_tx` | | |
| `util_rx_pct` | `rxUtilization` | | `util_rx_in_bss` + `util_rx_other_bss` | | |
| `util_non_wifi_pct` | `nonWifiInterference` | | `util_non_wifi` | | |
| `clients` | `clientCount` | | `num_clients` | associations per SSID on this radio | `clients_*` |
| `radio_mac` | `macAddress` | `macaddr` | `mac` (covers 16 BSSIDs) | | |
| `bssids` | BSSID list (`getbssidsv1`) | | | `interfaces[].ssids[].bssid` via `radio.$ref` | |

`radio_mac`, `bssids` and `ap_mac` are not metrics: they fill the MAC index the sensor resolver uses.

`Summary` per building and interval adds `util_2_4_pct`, `util_5_pct`, `util_6_pct`: the mean `util_pct` of the radios per band of the APs that are up.

## Sensor side, UXI: `SensorTest` and `WirelessKpi`

UXI Data Push: `code`, `timestamp`, flat `context`, metrics flat on the top level. `context.wifi_frequency` is in GHz.

| Normalized | UXI test | UXI field | Conversion |
|---|---|---|---|
| `assoc_time_s` | AP_ASSOC | `connect_time_milliseconds` | / 1000 |
| `radius_time_s` | IEEE8021X_AUTH, AP_ASSOC | `eap_time_seconds` | |
| `dhcp_time_s` | DHCP | `dora_time_milliseconds` | / 1000 |
| `dns_time_s` | DNS_RESOLVE | `resolve_time_milliseconds` | / 1000 |
| `mos` | VOIP_MOS | `mean_opinion_score` | estimate from a TCP ping |
| `http_dl_mbps`, `http_ul_mbps` | IPERF3 / IPERF2 | `speed_download_bps`, `speed_upload_bps` | / 1e6 (assumption: legacy HTTP_DL/UL = iPerf3) |
| `internet_dl_mbps` | SPEED, LIBRESPEED | `speed_download_bps` | / 1e6 |
| `latency_ms`, `jitter_ms`, `packet_loss_pct` | PING, VOIP_MOS | `latency_milliseconds`, `jitter_milliseconds`, packets | not a KPI, kept on the test |
| `band` | all | `context.wifi_frequency` | GHz to 2.4 / 5 / 6 |
| `network_type` | all | `context.interface_name` / `interface_type` | eth* = lan (no band) |
| building | all | `context.hierarchy_node_name` | UXI group = Aruba site name, via `subscriptions.yaml` |
| dedup key | all | sensor, code, service, target, network, timestamp | no unique id per result in UXI |

`WirelessKpi`: mean of each field per subscription, 15 minute interval, band and network type. AP_SCAN, WIFI_STATS and other tests are parsed but feed no KPI.

## Sensor side, Orb: `SensorExperience`

| Normalized | Orb dataset | Orb field | Conversion |
|---|---|---|---|
| `orb_score`, `responsiveness_score`, `reliability_score`, `speed_score` | scores | same names | mean |
| `latency_ms`, `jitter_ms` | responsiveness | `latency_avg_us`, `jitter_avg_us` | / 1000 |
| `packet_loss_pct` | responsiveness | `packet_loss_pct` | |
| `router_latency_ms`, `router_packet_loss_pct` | responsiveness | `router_latency_avg_us`, `router_packet_loss_pct` | / 1000 |
| `dns_time_s`, `web_ttfb_s` | web_responsiveness | `dns_us`, `ttfb_us` | / 1e6 |
| `internet_dl_mbps`, `internet_ul_mbps` | speed | `download_kbps`, `upload_kbps` | / 1000 |
| `rssi_dbm`, `tx_phy_mbps`, `rx_phy_mbps` | wifi_link | `rssi_avg`, `tx_rate_mbps`, `rx_rate_mbps` | mean |
| `band`, `channel`, `channel_width_mhz`, `phy_mode` | wifi_link | `channel_band`, `channel_number`, `channel_width`, `phy_mode` | width "0" and "Unknown" become empty |
| `ap_changes` | all | `bssid` | number of BSSID changes between samples |
| `ap_name`, `ap_serial`, building | all | `bssid` | resolver: exact BSSID, else radio MAC (low 4 bits zero), then AP, then subscription; else `unassigned` |
| `mos_est` | | | reserved, empty; never in `WirelessKpi.mos` |

The BSSID is used by the resolver only and is not stored in the normalized rows.
