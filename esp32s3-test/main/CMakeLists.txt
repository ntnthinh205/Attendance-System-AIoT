set(HYBRID_GENERATED "${CMAKE_CURRENT_BINARY_DIR}/hybrid_generated")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${PROJECT_DIR}/gallery_snapshot.bin" "${PROJECT_DIR}/edge_config.json"
    "${PROJECT_DIR}/tools/prepare_hybrid.py" "${PROJECT_DIR}/face_quality.json"
    "${PROJECT_DIR}/../host/gallery/database.py" "${PROJECT_DIR}/../host/gallery/snapshot.py")
file(READ "${PROJECT_DIR}/edge_config.json" EDGE_CONFIG_JSON)
string(JSON EDGE_CA_PATH ERROR_VARIABLE EDGE_CA_ERROR GET "${EDGE_CONFIG_JSON}" server_ca_path)
if(NOT EDGE_CA_ERROR AND NOT EDGE_CA_PATH STREQUAL "")
    if(NOT IS_ABSOLUTE "${EDGE_CA_PATH}")
        set(EDGE_CA_PATH "${PROJECT_DIR}/${EDGE_CA_PATH}")
    endif()
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${EDGE_CA_PATH}")
endif()
execute_process(COMMAND "${PYTHON}" "${PROJECT_DIR}/tools/prepare_hybrid.py"
    --database "${PROJECT_DIR}/faces.json" --snapshot "${PROJECT_DIR}/gallery_snapshot.bin"
    --config "${PROJECT_DIR}/edge_config.json" --quality "${PROJECT_DIR}/face_quality.json" --output "${HYBRID_GENERATED}"
    RESULT_VARIABLE HYBRID_RESULT)
if(NOT HYBRID_RESULT EQUAL 0)
    message(FATAL_ERROR "Cannot prepare hybrid gallery/configuration")
endif()
idf_component_register(
    SRCS "app_main.c" "camera_stream.c" "face_embedding.cpp" "hybrid_recognition.cpp" "local_manager.cpp"
    PRIV_REQUIRES esp_timer esp_driver_usb_serial_jtag mbedtls esp_psram vfs
                  esp_wifi esp_event esp_netif esp_http_client esp_http_server nvs_flash espressif__cjson lwip esp_hw_support
    INCLUDE_DIRS "." "${HYBRID_GENERATED}"
    EMBED_FILES "${HYBRID_GENERATED}/edge_gallery.bin" "local_manager.html"
)
