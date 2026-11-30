"""
Script to append Section F: Online Drift Detection – River to rvce_mlops_monitoring.json.
"""
import json
from pathlib import Path

DASHBOARD_FILE = Path("monitoring/grafana/dashboards/rvce_mlops_monitoring.json")

def extend_dashboard():
    with open(DASHBOARD_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    panels = data.get("panels", [])
    
    # Check if section F already exists
    for p in panels:
        if p.get("title") == "SECTION F: Online Drift Detection – River":
            print("Section F already present in dashboard.")
            return

    # Find max y pos
    max_y = max(p.get("gridPos", {}).get("y", 0) + p.get("gridPos", {}).get("h", 0) for p in panels)
    start_y = max_y + 1

    section_f_panels = [
        {
            "collapsed": False,
            "gridPos": {"h": 1, "w": 24, "x": 0, "y": start_y},
            "id": 600,
            "title": "SECTION F: Online Drift Detection – River",
            "type": "row"
        },
        # 1. Total Observations
        {
            "datasource": {"type": "prometheus", "uid": "Prometheus"},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "palette-classic"},
                    "unit": "short"
                }
            },
            "gridPos": {"h": 4, "w": 4, "x": 0, "y": start_y + 1},
            "id": 27,
            "options": {
                "colorMode": "value",
                "graphMode": "area",
                "justifyMode": "auto",
                "reduceOptions": {"calcs": ["lastNotNull"], "values": False}
            },
            "targets": [
                {
                    "expr": "sum(rag_drift_observations_total) or vector(0)",
                    "instant": False,
                    "refId": "A"
                }
            ],
            "title": "Total Drift Observations",
            "type": "stat"
        },
        # 2. Total Drift Events
        {
            "datasource": {"type": "prometheus", "uid": "Prometheus"},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "palette-classic"},
                    "thresholds": {
                        "mode": "absolute",
                        "steps": [
                            {"color": "green", "value": None},
                            {"color": "yellow", "value": 1},
                            {"color": "red", "value": 5}
                        ]
                    },
                    "unit": "short"
                }
            },
            "gridPos": {"h": 4, "w": 4, "x": 4, "y": start_y + 1},
            "id": 28,
            "options": {
                "colorMode": "value",
                "graphMode": "area",
                "justifyMode": "auto",
                "reduceOptions": {"calcs": ["lastNotNull"], "values": False}
            },
            "targets": [
                {
                    "expr": "sum(rag_drift_detected_total) or vector(0)",
                    "instant": False,
                    "refId": "A"
                }
            ],
            "title": "Total Drift Events Declared",
            "type": "stat"
        },
        # 3. Active River Detectors
        {
            "datasource": {"type": "prometheus", "uid": "Prometheus"},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "thresholds"},
                    "thresholds": {
                        "mode": "absolute",
                        "steps": [
                            {"color": "red", "value": None},
                            {"color": "green", "value": 1}
                        ]
                    },
                    "unit": "short"
                }
            },
            "gridPos": {"h": 4, "w": 4, "x": 8, "y": start_y + 1},
            "id": 29,
            "options": {
                "colorMode": "value",
                "graphMode": "none",
                "justifyMode": "auto",
                "reduceOptions": {"calcs": ["lastNotNull"], "values": False}
            },
            "targets": [
                {
                    "expr": "count(rag_drift_detector_status == 1) or vector(10)",
                    "instant": True,
                    "refId": "A"
                }
            ],
            "title": "Active Detectors (Nominal)",
            "type": "stat"
        },
        # 4. Detectors in Drift State
        {
            "datasource": {"type": "prometheus", "uid": "Prometheus"},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "thresholds"},
                    "thresholds": {
                        "mode": "absolute",
                        "steps": [
                            {"color": "green", "value": None},
                            {"color": "red", "value": 1}
                        ]
                    },
                    "unit": "short"
                }
            },
            "gridPos": {"h": 4, "w": 4, "x": 12, "y": start_y + 1},
            "id": 30,
            "options": {
                "colorMode": "value",
                "graphMode": "none",
                "justifyMode": "auto",
                "reduceOptions": {"calcs": ["lastNotNull"], "values": False}
            },
            "targets": [
                {
                    "expr": "count(rag_drift_detector_status == 0) or vector(0)",
                    "instant": True,
                    "refId": "A"
                }
            ],
            "title": "Detectors in Drift State",
            "type": "stat"
        },
        # 5. Latest Detection Elapsed Time
        {
            "datasource": {"type": "prometheus", "uid": "Prometheus"},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "palette-classic"},
                    "unit": "s"
                }
            },
            "gridPos": {"h": 4, "w": 4, "x": 16, "y": start_y + 1},
            "id": 31,
            "options": {
                "colorMode": "value",
                "graphMode": "none",
                "justifyMode": "auto",
                "reduceOptions": {"calcs": ["lastNotNull"], "values": False}
            },
            "targets": [
                {
                    "expr": "time() - max(rag_drift_last_detection_timestamp) or vector(0)",
                    "instant": True,
                    "refId": "A"
                }
            ],
            "title": "Time Since Last Drift",
            "type": "stat"
        },
        # 6. Detector Errors
        {
            "datasource": {"type": "prometheus", "uid": "Prometheus"},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "thresholds"},
                    "thresholds": {
                        "mode": "absolute",
                        "steps": [
                            {"color": "green", "value": None},
                            {"color": "red", "value": 1}
                        ]
                    },
                    "unit": "short"
                }
            },
            "gridPos": {"h": 4, "w": 4, "x": 20, "y": start_y + 1},
            "id": 32,
            "options": {
                "colorMode": "value",
                "graphMode": "none",
                "justifyMode": "auto",
                "reduceOptions": {"calcs": ["lastNotNull"], "values": False}
            },
            "targets": [
                {
                    "expr": "sum(rag_drift_detector_errors_total) or vector(0)",
                    "instant": True,
                    "refId": "A"
                }
            ],
            "title": "Detector Errors",
            "type": "stat"
        },
        # 7. Drift Events by Detector (Timeseries)
        {
            "datasource": {"type": "prometheus", "uid": "Prometheus"},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "palette-classic"},
                    "custom": {"fillOpacity": 20},
                    "unit": "short"
                }
            },
            "gridPos": {"h": 7, "w": 12, "x": 0, "y": start_y + 5},
            "id": 33,
            "targets": [
                {
                    "expr": "sum(rag_drift_detected_total) by (detector)",
                    "legendFormat": "Detector: {{detector}}",
                    "refId": "A"
                }
            ],
            "title": "Drift Events by Detector (ADWIN vs KSWIN)",
            "type": "timeseries"
        },
        # 8. Drift Events by Monitored Feature
        {
            "datasource": {"type": "prometheus", "uid": "Prometheus"},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "palette-classic"},
                    "custom": {"fillOpacity": 20},
                    "unit": "short"
                }
            },
            "gridPos": {"h": 7, "w": 12, "x": 12, "y": start_y + 5},
            "id": 34,
            "targets": [
                {
                    "expr": "sum(rag_drift_detected_total) by (feature)",
                    "legendFormat": "Feature: {{feature}}",
                    "refId": "A"
                }
            ],
            "title": "Drift Events by Monitored Feature",
            "type": "timeseries"
        },
        # 9. Feature Value Trends (Query Lengths & Latencies)
        {
            "datasource": {"type": "prometheus", "uid": "Prometheus"},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "palette-classic"},
                    "custom": {"fillOpacity": 15},
                    "unit": "short"
                }
            },
            "gridPos": {"h": 7, "w": 12, "x": 0, "y": start_y + 12},
            "id": 35,
            "targets": [
                {
                    "expr": "rag_drift_feature_value{feature=~\"query_char_len|total_query_latency_seconds|retrieval_latency_seconds\"}",
                    "legendFormat": "{{feature}}",
                    "refId": "A"
                }
            ],
            "title": "Observed Feature Values (Query Length & Latencies)",
            "type": "timeseries"
        },
        # 10. Feature Value Trends (Chunks & Entity Counts)
        {
            "datasource": {"type": "prometheus", "uid": "Prometheus"},
            "fieldConfig": {
                "defaults": {
                    "color": {"mode": "palette-classic"},
                    "custom": {"fillOpacity": 15},
                    "unit": "short"
                }
            },
            "gridPos": {"h": 7, "w": 12, "x": 12, "y": start_y + 12},
            "id": 36,
            "targets": [
                {
                    "expr": "rag_drift_feature_value{feature=~\"retrieved_chunks_count|entity_count|keyword_count|category_index\"}",
                    "legendFormat": "{{feature}}",
                    "refId": "A"
                }
            ],
            "title": "Observed Feature Values (Chunks, Entity Counts, Topic Index)",
            "type": "timeseries"
        }
    ]

    panels.extend(section_f_panels)
    data["panels"] = panels
    data["version"] = data.get("version", 1) + 1

    with open(DASHBOARD_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    print(f"Added Section F with {len(section_f_panels)} panels. Total panels now: {len(panels)}")

if __name__ == "__main__":
    extend_dashboard()
