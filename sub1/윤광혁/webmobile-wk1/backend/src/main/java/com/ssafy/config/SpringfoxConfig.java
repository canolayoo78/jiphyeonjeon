/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  org.springframework.beans.BeansException
 *  org.springframework.beans.factory.config.BeanPostProcessor
 *  org.springframework.context.annotation.Bean
 *  org.springframework.context.annotation.Configuration
 *  org.springframework.core.annotation.Order
 *  org.springframework.util.ReflectionUtils
 *  org.springframework.web.servlet.mvc.method.RequestMappingInfoHandlerMapping
 *  springfox.documentation.spring.web.plugins.WebFluxRequestHandlerProvider
 *  springfox.documentation.spring.web.plugins.WebMvcRequestHandlerProvider
 */
package com.ssafy.config;

import java.lang.reflect.Field;
import java.util.List;
import java.util.stream.Collectors;
import org.springframework.beans.BeansException;
import org.springframework.beans.factory.config.BeanPostProcessor;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.annotation.Order;
import org.springframework.util.ReflectionUtils;
import org.springframework.web.servlet.mvc.method.RequestMappingInfoHandlerMapping;
import springfox.documentation.spring.web.plugins.WebFluxRequestHandlerProvider;
import springfox.documentation.spring.web.plugins.WebMvcRequestHandlerProvider;

@Configuration
public class SpringfoxConfig {
    @Bean
    @Order(value=-2147483648)
    public static BeanPostProcessor springfoxHandlerProviderBeanPostProcessor() {
        return new BeanPostProcessor(){

            public Object postProcessAfterInitialization(Object bean, String beanName) throws BeansException {
                if (bean instanceof WebMvcRequestHandlerProvider) {
                    SpringfoxConfig.customizeSpringfoxHandlerMappings(SpringfoxConfig.getHandlerMappings(bean, "handlerMappings"));
                } else if (bean instanceof WebFluxRequestHandlerProvider) {
                    SpringfoxConfig.customizeSpringfoxHandlerMappings(SpringfoxConfig.getHandlerMappings(bean, "handlerMappings"));
                }
                return bean;
            }
        };
    }

    private static List<RequestMappingInfoHandlerMapping> getHandlerMappings(Object bean, String fieldName) {
        Field field = ReflectionUtils.findField(bean.getClass(), (String)fieldName);
        if (field == null) {
            throw new IllegalStateException("handlerMappings field not found in " + String.valueOf(bean.getClass()));
        }
        ReflectionUtils.makeAccessible((Field)field);
        try {
            return (List)field.get(bean);
        }
        catch (IllegalAccessException ex) {
            throw new IllegalStateException(ex);
        }
    }

    private static void customizeSpringfoxHandlerMappings(List<RequestMappingInfoHandlerMapping> mappings) {
        List copy = mappings.stream().filter(mapping -> mapping.getPatternParser() == null).collect(Collectors.toList());
        mappings.clear();
        mappings.addAll(copy);
    }
}

