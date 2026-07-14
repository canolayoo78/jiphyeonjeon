package com.ssafy.config;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.web.servlet.NoHandlerFoundException;

import com.ssafy.common.exception.handler.NotFoundHandler;

class SpaRoutingTest {
    @Test
    void rootReturnsReactIndex() throws Exception {
        ResponseEntity<String> response = new IndexController().serveIndex();

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(response.getBody()).contains("<div id=\"root\"></div>");
    }

    @Test
    void clientRouteReturnsReactIndex() {
        ResponseEntity<String> response = handler().renderDefaultPage(notFound("/history"));

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(response.getBody()).contains("<div id=\"root\"></div>");
    }

    @Test
    void apiAndMissingAssetDoNotReturnSpaIndex() {
        assertThat(handler().renderDefaultPage(notFound("/api/v1/missing")).getStatusCode())
                .isEqualTo(HttpStatus.NOT_FOUND);
        assertThat(handler().renderDefaultPage(notFound("/assets/missing.js")).getStatusCode())
                .isEqualTo(HttpStatus.NOT_FOUND);
    }

    private NotFoundHandler handler() {
        NotFoundHandler handler = new NotFoundHandler();
        ReflectionTestUtils.setField(handler, "defaultFile", "/dist/index.html");
        return handler;
    }

    private NoHandlerFoundException notFound(String path) {
        return new NoHandlerFoundException("GET", path, new HttpHeaders());
    }
}
