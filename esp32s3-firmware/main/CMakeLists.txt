set(HYBRID_GENERATED "${CMAKE_CURRENT_BINARY_DIR}/hybrid_generated")
idf_build_get_property(INITIAL_ENROLLMENT INITIAL_ENROLLMENT)
set(FACE_MODEL_CONFIG "${PROJECT_DIR}/face_model.json")
file(READ "${FACE_MODEL_CONFIG}" FACE_MODEL_JSON)
string(JSON FACE_ARTIFACT GET "${FACE_MODEL_JSON}" artifact)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${FACE_MODEL_CONFIG}" "${PROJECT_DIR}/../host/gallery/model.py"
    "${PROJECT_DIR}/tools/prepare_hybrid.py" "${PROJECT_DIR}/face_quality.json"
    "${PROJECT_DIR}/../host/gallery/database.py" "${PROJECT_DIR}/../host/gallery/snapshot.py")
if(NOT FACE_ARTIFACT STREQUAL "")
    cmake_path(ABSOLUTE_PATH FACE_ARTIFACT BASE_DIRECTORY "${PROJECT_DIR}")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${FACE_ARTIFACT}")
endif()
if(INITIAL_ENROLLMENT)
    set(ENROLLMENT_ARG --initial-enrollment)
    set(APP_SOURCES "initial_enrollment.cpp")
else()
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
        "${PROJECT_DIR}/gallery_snapshot.bin" "${PROJECT_DIR}/edge_config.json")
    file(READ "${PROJECT_DIR}/edge_config.json" EDGE_CONFIG_JSON)
    string(JSON EDGE_CA_PATH ERROR_VARIABLE EDGE_CA_ERROR GET "${EDGE_CONFIG_JSON}" server_ca_path)
    if(NOT EDGE_CA_ERROR AND NOT EDGE_CA_PATH STREQUAL "")
        if(NOT IS_ABSOLUTE "${EDGE_CA_PATH}")
            set(EDGE_CA_PATH "${PROJECT_DIR}/${EDGE_CA_PATH}")
        endif()
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${EDGE_CA_PATH}")
    endif()
    set(APP_SOURCES "hybrid_recognition.cpp" "local_manager.cpp")
    set(APP_FILES "${HYBRID_GENERATED}/edge_gallery.bin" "local_manager.html"
        "${HYBRID_GENERATED}/local_manager.html.gz")
    set(APP_REQUIRES esp-tls esp_wifi esp_event esp_netif esp_http_client esp_http_server nvs_flash
                     espressif__cjson lwip esp_hw_support)
endif()
if(NOT CMAKE_BUILD_EARLY_EXPANSION)
    execute_process(COMMAND "${PYTHON}" "${PROJECT_DIR}/tools/prepare_hybrid.py"
        --snapshot "${PROJECT_DIR}/gallery_snapshot.bin"
        --config "${PROJECT_DIR}/edge_config.json" --quality "${PROJECT_DIR}/face_quality.json"
        --model-config "${FACE_MODEL_CONFIG}" --output "${HYBRID_GENERATED}"
        ${ENROLLMENT_ARG}
        RESULT_VARIABLE HYBRID_RESULT)
    if(NOT HYBRID_RESULT EQUAL 0)
        message(FATAL_ERROR "Cannot prepare hybrid gallery/configuration")
    endif()
    if(NOT INITIAL_ENROLLMENT)
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "local_manager.html")
        execute_process(COMMAND "${PYTHON}" -c
            "import gzip,sys; from pathlib import Path; Path(sys.argv[2]).write_bytes(gzip.compress(Path(sys.argv[1]).read_bytes(), mtime=0))"
            "${CMAKE_CURRENT_SOURCE_DIR}/local_manager.html"
            "${HYBRID_GENERATED}/local_manager.html.gz"
            COMMAND_ERROR_IS_FATAL ANY)
    endif()
endif()
idf_component_register(
    SRCS "app_main.c" "camera_stream.c" "face_embedding.cpp" ${APP_SOURCES}
    PRIV_REQUIRES esp_timer esp_driver_usb_serial_jtag mbedtls esp_psram vfs ${APP_REQUIRES}
    INCLUDE_DIRS "." "${HYBRID_GENERATED}"
    EMBED_FILES ${APP_FILES}
)

if(INITIAL_ENROLLMENT)
    target_compile_definitions(${COMPONENT_LIB} PRIVATE INITIAL_ENROLLMENT=1)
endif()

if(NOT FACE_ARTIFACT STREQUAL "")
    idf_component_get_property(espdl_dir espressif__esp-dl COMPONENT_DIR)
    set(cmake_dir "${espdl_dir}/fbs_loader/cmake")
    include("${cmake_dir}/utilities.cmake")
    target_add_aligned_binary_data(${COMPONENT_LIB} "${HYBRID_GENERATED}/configured_face.espdl" BINARY)
endif()
