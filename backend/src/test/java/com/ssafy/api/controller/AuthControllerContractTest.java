package com.ssafy.api.controller;

import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import com.ssafy.api.service.UserService;
import com.ssafy.common.util.JwtTokenUtil;
import com.ssafy.db.entity.User;

class AuthControllerContractTest {
    private MockMvc mockMvc;
    private UserService userService;
    private PasswordEncoder passwordEncoder;

    @BeforeEach
    void setUp() {
        userService = mock(UserService.class);
        passwordEncoder = mock(PasswordEncoder.class);

        AuthController controller = new AuthController();
        controller.userService = userService;
        controller.passwordEncoder = passwordEncoder;
        mockMvc = MockMvcBuilders.standaloneSetup(controller).build();

        new JwtTokenUtil("contract-test-secret-key", 60000);
    }

    @Test
    void loginReturnsAccessTokenForValidCredentials() throws Exception {
        User user = new User();
        user.setUserId("ssafy");
        user.setPassword("encoded-password");
        when(userService.getUserByUserId("ssafy")).thenReturn(user);
        when(passwordEncoder.matches("password!1", "encoded-password")).thenReturn(true);

        mockMvc.perform(post("/api/v1/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"id\":\"ssafy\",\"password\":\"password!1\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.statusCode").value(200))
                .andExpect(jsonPath("$.accessToken").isNotEmpty());
    }

    @Test
    void loginReturnsUnauthorizedForWrongPassword() throws Exception {
        User user = new User();
        user.setUserId("ssafy");
        user.setPassword("encoded-password");
        when(userService.getUserByUserId("ssafy")).thenReturn(user);
        when(passwordEncoder.matches(anyString(), anyString())).thenReturn(false);

        mockMvc.perform(post("/api/v1/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"id\":\"ssafy\",\"password\":\"wrong-password\"}"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.statusCode").value(401))
                .andExpect(jsonPath("$.message").value("잘못된 비밀번호입니다."));
    }

    @Test
    void loginReturnsNotFoundForUnknownUser() throws Exception {
        when(userService.getUserByUserId("unknown")).thenReturn(null);

        mockMvc.perform(post("/api/v1/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"id\":\"unknown\",\"password\":\"password!1\"}"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.statusCode").value(404))
                .andExpect(jsonPath("$.message").value("존재하지 않는 계정입니다."));
    }
}
